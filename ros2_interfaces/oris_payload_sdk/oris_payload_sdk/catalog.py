# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
Public ROS2 endpoint catalog (GNSS/INS topics 9 + service functions 6).

This module has no ROS dependency so that the catalog can be inspected,
documented and unit-tested on any Python 3.10+ environment.

Rates are the *configured* publishing rates defined in the interface
specification, not measured values.
"""

from dataclasses import dataclass
from typing import Dict, Tuple

#: ROS2 package that provides the MicroStrain message types. It is an
#: external, officially distributed dependency (MIT License); this SDK does
#: not redefine or substitute these types.
MICROSTRAIN_MSGS_PACKAGE = 'microstrain_inertial_msgs'


@dataclass(frozen=True)
class TopicSpec:
    """One GNSS/INS topic of the public interface."""

    key: str
    name: str
    msg_type: str
    rate_hz: float
    description: str

    @property
    def package(self) -> str:
        """Return the ROS2 package that defines ``msg_type``."""
        return self.msg_type.split('/', 1)[0]

    @property
    def is_vendor_type(self) -> bool:
        """Return True if the type comes from the MicroStrain package."""
        return self.package == MICROSTRAIN_MSGS_PACKAGE


@dataclass(frozen=True)
class ServiceFunctionSpec:
    """One activate/deactivate service pair, counted as one function."""

    key: str
    activate: str
    deactivate: str
    srv_type: str
    description: str
    #: True when activating the function may cause physical motion of the
    #: robot or a payload (locomotion, gimbal). Such calls require an
    #: explicit operator approval in addition to ``execute=True``.
    physical_effect: bool
    effect_note: str

    def endpoint(self, action: str) -> str:
        """Return the service name for ``action`` ('activate'|'deactivate')."""
        if action == 'activate':
            return self.activate
        if action == 'deactivate':
            return self.deactivate
        raise ValueError("action must be 'activate' or 'deactivate'")


GNSS_TOPICS: Tuple[TopicSpec, ...] = (
    TopicSpec('gnss1_llh_position', '/gnss/gnss_1/llh_position',
              'sensor_msgs/msg/NavSatFix', 2.0,
              'Raw GNSS position (WGS84)'),
    TopicSpec('ekf_llh_position', '/gnss/ekf/llh_position',
              'sensor_msgs/msg/NavSatFix', 10.0,
              'Fused (EKF) position (WGS84)'),
    TopicSpec('ekf_odometry_earth', '/gnss/ekf/odometry_earth',
              'nav_msgs/msg/Odometry', 10.0,
              'Fused odometry in ECEF frame'),
    TopicSpec('gnss1_velocity', '/gnss/gnss_1/velocity',
              'geometry_msgs/msg/TwistWithCovarianceStamped', 2.0,
              'GNSS velocity (ENU)'),
    TopicSpec('imu_data', '/gnss/imu/data',
              'sensor_msgs/msg/Imu', 100.0,
              'Attitude and inertial data'),
    TopicSpec('gnss1_fix_info', '/gnss/mip/gnss_1/fix_info',
              'microstrain_inertial_msgs/msg/MipGnssFixInfo', 2.0,
              'GNSS fix quality'),
    TopicSpec('ekf_filter_status', '/gnss/mip/ekf/status',
              'microstrain_inertial_msgs/msg/MipFilterStatus', 1.0,
              'EKF filter status'),
    TopicSpec('ekf_human_readable_status', '/gnss/ekf/status',
              'microstrain_inertial_msgs/msg/HumanReadableStatus', 1.0,
              'Human readable device/filter status'),
    TopicSpec('ekf_gnss_position_aiding_status',
              '/gnss/mip/ekf/gnss_position_aiding_status',
              'microstrain_inertial_msgs/msg/'
              'MipFilterGnssPositionAidingStatus', 1.0,
              'GNSS position aiding status of the EKF'),
)

SERVICE_FUNCTIONS: Tuple[ServiceFunctionSpec, ...] = (
    ServiceFunctionSpec(
        'solution_map',
        '/argus_mission_runner/activate_solution_map',
        '/argus_mission_runner/deactivate_solution_map',
        'std_srvs/srv/Empty', 'Map based autonomous navigation',
        True, 'Enables autonomous navigation; the robot may move.'),
    ServiceFunctionSpec(
        'solution_mapping',
        '/argus_mission_runner/activate_solution_mapping',
        '/argus_mission_runner/deactivate_solution_mapping',
        'std_srvs/srv/Empty', 'LiDAR based SLAM (mapping)',
        True, 'Changes the operating mode of the robot.'),
    ServiceFunctionSpec(
        'solution_gps',
        '/argus_mission_runner/activate_solution_gps',
        '/argus_mission_runner/deactivate_solution_gps',
        'std_srvs/srv/Empty', 'GPS based autonomous navigation',
        True, 'Enables autonomous navigation; the robot may move.'),
    ServiceFunctionSpec(
        'device_manager',
        '/argus_builtin_runner/activate_device_manager',
        '/argus_builtin_runner/deactivate_device_manager',
        'std_srvs/srv/Empty', 'Device health check and management',
        False, 'No motion expected.'),
    ServiceFunctionSpec(
        'bag_recorder',
        '/argus_builtin_runner/activate_bag_recorder',
        '/argus_builtin_runner/deactivate_bag_recorder',
        'std_srvs/srv/Empty', 'ROS bag data recording',
        False, 'No motion expected. Recorded data may need privacy review.'),
    ServiceFunctionSpec(
        'gremsy_box',
        '/argus_builtin_runner/activate_gremsy_box',
        '/argus_builtin_runner/deactivate_gremsy_box',
        'std_srvs/srv/Empty', 'Camera gimbal control interface',
        True, 'Starts the gimbal control interface; the gimbal may move.'),
)

TOPICS_BY_KEY: Dict[str, TopicSpec] = {t.key: t for t in GNSS_TOPICS}
SERVICES_BY_KEY: Dict[str, ServiceFunctionSpec] = {
    s.key: s for s in SERVICE_FUNCTIONS}


def resolve_name(namespace: str, name: str) -> str:
    """
    Prefix an absolute endpoint name with a robot namespace.

    >>> resolve_name('', '/gnss/imu/data')
    '/gnss/imu/data'
    >>> resolve_name('robot1', '/gnss/imu/data')
    '/robot1/gnss/imu/data'
    """
    if not name.startswith('/'):
        raise ValueError(f'endpoint name must be absolute: {name!r}')
    ns = (namespace or '').strip().strip('/')
    if not ns:
        return name
    for part in ns.split('/'):
        if not part or not (part[0].isalpha() or part[0] == '_') or not all(
                c.isalnum() or c == '_' for c in part):
            raise ValueError(f'invalid ROS namespace: {namespace!r}')
    return f'/{ns}{name}'


def get_topic(key: str) -> TopicSpec:
    """Return the topic spec for ``key`` or raise KeyError with choices."""
    try:
        return TOPICS_BY_KEY[key]
    except KeyError:
        raise KeyError(
            f'unknown topic key {key!r}; choices: {sorted(TOPICS_BY_KEY)}'
        ) from None


def get_service_function(key: str) -> ServiceFunctionSpec:
    """Return the service function spec for ``key``."""
    try:
        return SERVICES_BY_KEY[key]
    except KeyError:
        raise KeyError(
            f'unknown service function {key!r}; '
            f'choices: {sorted(SERVICES_BY_KEY)}'
        ) from None
