# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
Mock robot node for SDK development and tests (NO real hardware).

Publishes SYNTHETIC data on the 9 GNSS/INS topics at their configured
rates and serves the 12 activate/deactivate ``std_srvs/Empty`` services.
Service handlers only log and record the request; nothing moves.

MicroStrain topics are published only when ``microstrain_inertial_msgs``
is installed; otherwise they are skipped (no substitute type is used).

Scenarios (``--scenario``): normal, no_fix, invalid, stale, partial.
"""

import argparse
import math
import sys
from typing import Dict, List

import rclpy
from rclpy.duration import Duration
from rclpy.node import Node
from std_srvs.srv import Empty

from ..catalog import GNSS_TOPICS, SERVICE_FUNCTIONS
from ..config import SdkConfig
from ..gnss import load_message_type

SCENARIOS = ('normal', 'no_fix', 'invalid', 'stale', 'partial')
WGS84_A = 6378137.0
WGS84_E2 = 6.69437999014e-3


def llh_to_ecef(lat_deg: float, lon_deg: float, alt_m: float):
    """Convert WGS84 geodetic coordinates to ECEF (m)."""
    lat, lon = math.radians(lat_deg), math.radians(lon_deg)
    n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * math.sin(lat) ** 2)
    return ((n + alt_m) * math.cos(lat) * math.cos(lon),
            (n + alt_m) * math.cos(lat) * math.sin(lon),
            (n * (1.0 - WGS84_E2) + alt_m) * math.sin(lat))


class MockRobot(Node):
    """Synthetic publisher/service server. For tests only."""

    def __init__(self, config: SdkConfig, scenario: str = 'normal',
                 rate_scale: float = 1.0, latitude: float = 0.0,
                 longitude: float = 0.0, altitude: float = 0.0):
        super().__init__('oris_mock_robot')
        if scenario not in SCENARIOS:
            raise ValueError(f'unknown scenario {scenario!r}')
        self.scenario = scenario
        self.llh = (latitude, longitude, altitude)
        self.calls: List[str] = []
        self.active: Dict[str, bool] = {}
        self.skipped_topics: List[str] = []
        self._pubs = []
        topics = GNSS_TOPICS[:4] if scenario == 'partial' else GNSS_TOPICS
        for spec in topics:
            try:
                msg_cls = load_message_type(spec.msg_type)
            except ImportError as exc:
                self.skipped_topics.append(spec.name)
                self.get_logger().warning(f'skip {spec.name}: {exc}')
                continue
            pub = self.create_publisher(msg_cls, config.resolve(spec.name),
                                        10)
            fill = getattr(self, '_fill_' + spec.key)
            self._pubs.append(pub)
            self.create_timer(
                1.0 / (spec.rate_hz * rate_scale),
                lambda p=pub, c=msg_cls, f=fill: p.publish(f(c())))
        functions = (SERVICE_FUNCTIONS[:3] if scenario == 'partial'
                     else SERVICE_FUNCTIONS)
        for fn in functions:
            for action in ('activate', 'deactivate'):
                self.create_service(
                    Empty, config.resolve(fn.endpoint(action)),
                    lambda req, res, k=fn.key, a=action:
                        self._on_service(k, a, res))
        self.get_logger().info(
            f'MOCK robot started (scenario={scenario}); synthetic data '
            'only, no hardware is controlled.')

    # -- services ---------------------------------------------------------
    def _on_service(self, key: str, action: str, response):
        self.calls.append(f'{key}.{action}')
        self.active[key] = action == 'activate'
        self.get_logger().info(f'MOCK {action} {key} (no physical action)')
        return response

    # -- helpers ----------------------------------------------------------
    def _stamp(self, header, frame_id: str) -> None:
        now = self.get_clock().now()
        if self.scenario == 'stale':
            now = now - Duration(seconds=10.0)
        header.stamp = now.to_msg()
        header.frame_id = frame_id

    def _navsat(self, msg):
        self._stamp(msg.header, 'gnss_link')
        lat, lon, alt = self.llh
        msg.status.status = 0   # STATUS_FIX
        msg.status.service = 1  # SERVICE_GPS
        if self.scenario == 'no_fix':
            msg.status.status = -1
        elif self.scenario == 'invalid':
            lat = lon = float('nan')
        msg.latitude, msg.longitude, msg.altitude = lat, lon, alt
        msg.position_covariance = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0,
                                   0.0, 0.0, 4.0]
        msg.position_covariance_type = 2  # DIAGONAL_KNOWN
        return msg

    # -- standard message topics -----------------------------------------
    def _fill_gnss1_llh_position(self, msg):
        return self._navsat(msg)

    def _fill_ekf_llh_position(self, msg):
        return self._navsat(msg)

    def _fill_ekf_odometry_earth(self, msg):
        self._stamp(msg.header, 'earth')
        msg.child_frame_id = 'base_link'
        x, y, z = llh_to_ecef(*self.llh)
        msg.pose.pose.position.x = x
        msg.pose.pose.position.y = y
        msg.pose.pose.position.z = z
        msg.pose.pose.orientation.w = 1.0
        return msg

    def _fill_gnss1_velocity(self, msg):
        self._stamp(msg.header, 'gnss_link')
        return msg

    def _fill_imu_data(self, msg):
        self._stamp(msg.header, 'imu_link')
        msg.orientation.w = 1.0
        msg.linear_acceleration.z = 9.80665
        return msg

    # -- MicroStrain message topics (official types) ---------------------
    def _fill_gnss1_fix_info(self, msg):
        self._stamp(msg.header.header, 'gnss_link')
        msg.fix_type = 3 if self.scenario == 'no_fix' else 0  # NONE / 3D
        msg.num_sv = 0 if self.scenario == 'no_fix' else 12
        return msg

    def _fill_ekf_filter_status(self, msg):
        self._stamp(msg.header.header, 'imu_link')
        msg.filter_state = 4
        msg.dynamics_mode = 1
        return msg

    def _fill_ekf_human_readable_status(self, msg):
        self._stamp(msg.header, 'imu_link')
        msg.gnss_state = ('No Fix' if self.scenario == 'no_fix'
                          else '3D Fix')
        msg.filter_state = 'Full Nav'
        return msg

    def _fill_ekf_gnss_position_aiding_status(self, msg):
        self._stamp(msg.header.header, 'gnss_link')
        msg.receiver_id = 1
        msg.status.no_fix = self.scenario == 'no_fix'
        return msg


def main(argv=None) -> int:
    """Run the mock robot."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--config')
    parser.add_argument('--namespace')
    parser.add_argument('--scenario', choices=SCENARIOS, default='normal')
    parser.add_argument('--rate-scale', type=float, default=1.0)
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--ros-args' in argv:
        argv = argv[:argv.index('--ros-args')]
    args = parser.parse_args(argv)
    config = SdkConfig.load(args.config)
    if args.namespace is not None:
        config.namespace = args.namespace
        config.__post_init__()
    rclpy.init()
    node = MockRobot(config, args.scenario, args.rate_scale)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    return 0


if __name__ == '__main__':
    sys.exit(main())
