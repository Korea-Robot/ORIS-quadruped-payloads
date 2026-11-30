# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
Data validity checks and message summaries for the GNSS/INS topics.

Functions here use duck typing on ROS2 message objects (attribute access
only), so they work with real ``rclpy`` messages and with simple stand-ins
in unit tests. No ROS import is required.
"""

from dataclasses import dataclass, field
from enum import Enum
import math
from typing import Any, Dict, List, Optional, Sequence

# sensor_msgs/NavSatStatus constants
NAVSAT_STATUS_NO_FIX = -1
NAVSAT_VALID_STATUSES = (0, 1, 2)  # FIX, SBAS_FIX, GBAS_FIX
# sensor_msgs/NavSatFix covariance types
COVARIANCE_TYPE_UNKNOWN = 0
COVARIANCE_TYPE_NAMES = {0: 'UNKNOWN', 1: 'APPROXIMATED',
                         2: 'DIAGONAL_KNOWN', 3: 'KNOWN'}

# microstrain_inertial_msgs/MipGnssFixInfo FIX_TYPE_* constants
# (verified against microstrain_inertial_msgs 4.10.0 definitions)
MIP_FIX_TYPE_NAMES = {0: 'FIX_3D', 1: 'FIX_2D', 2: 'FIX_TIME_ONLY',
                      3: 'FIX_NONE', 4: 'FIX_INVALID', 5: 'FIX_RTK_FLOAT',
                      6: 'FIX_RTK_FIXED'}


class FixStatus(str, Enum):
    """GNSS fix status defined by the GNSS interface specification."""

    VALID = 'VALID'        # 유효
    NO_FIX = 'NO_FIX'      # 미수신
    INVALID = 'INVALID'    # 무효
    UNKNOWN = 'UNKNOWN'    # 미확인


@dataclass
class Sample:
    """A validated summary of one received message."""

    topic_key: str
    stamp_s: Optional[float]
    frame_id: str
    received_at_s: float
    data: Dict[str, Any]
    issues: List[str] = field(default_factory=list)

    @property
    def age_s(self) -> Optional[float]:
        """Return receive time minus header stamp, if a stamp exists."""
        if self.stamp_s is None:
            return None
        return self.received_at_s - self.stamp_s

    @property
    def valid(self) -> bool:
        """Return True when no validity issue was detected."""
        return not self.issues


def _finite(*values: float) -> bool:
    return all(isinstance(v, (int, float)) and math.isfinite(v)
               for v in values)


def stamp_to_seconds(stamp: Any) -> Optional[float]:
    """Convert a ``builtin_interfaces/Time`` like object to seconds."""
    if stamp is None:
        return None
    sec = getattr(stamp, 'sec', None)
    nanosec = getattr(stamp, 'nanosec', None)
    if sec is None or nanosec is None:
        return None
    return float(sec) + float(nanosec) * 1e-9


def find_header(msg: Any) -> Any:
    """
    Return the std_msgs/Header of ``msg``.

    MicroStrain ``MipHeader`` wraps a std_msgs/Header in ``header.header``.
    """
    header = getattr(msg, 'header', None)
    if header is not None and not hasattr(header, 'stamp'):
        header = getattr(header, 'header', None)
    return header


def check_header(header: Any, received_at_s: float, stale_after_s: float,
                 issues: List[str]) -> Optional[float]:
    """Check stamp/frame_id and staleness; return the stamp in seconds."""
    if header is None:
        issues.append('missing header')
        return None
    stamp_s = stamp_to_seconds(getattr(header, 'stamp', None))
    if stamp_s is None or stamp_s == 0.0:
        issues.append('header.stamp is zero or missing')
        return stamp_s
    age = received_at_s - stamp_s
    if age > stale_after_s:
        issues.append(f'STALE: sample is {age:.3f} s old '
                      f'(limit {stale_after_s:.3f} s)')
    elif age < -stale_after_s:
        issues.append(f'header.stamp is {-age:.3f} s in the future '
                      '(clock mismatch?)')
    return stamp_s


def classify_navsat_fix(status: int, latitude: float,
                        longitude: float) -> FixStatus:
    """Map NavSatFix status/coordinates to :class:`FixStatus`."""
    if status == NAVSAT_STATUS_NO_FIX:
        return FixStatus.NO_FIX
    if status not in NAVSAT_VALID_STATUSES:
        return FixStatus.UNKNOWN
    if not _finite(latitude, longitude):
        return FixStatus.INVALID
    if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
        return FixStatus.INVALID
    return FixStatus.VALID


def _diag3(cov: Sequence[float]) -> List[float]:
    return [float(cov[0]), float(cov[4]), float(cov[8])]


def summarize_navsatfix(msg: Any, issues: List[str]) -> Dict[str, Any]:
    """Summarize a sensor_msgs/NavSatFix."""
    status = int(getattr(getattr(msg, 'status', None), 'status', 99))
    lat, lon, alt = msg.latitude, msg.longitude, msg.altitude
    fix = classify_navsat_fix(status, lat, lon)
    if fix is FixStatus.NO_FIX:
        issues.append('NO_FIX: receiver reports no position fix')
    elif fix is FixStatus.INVALID:
        issues.append('latitude/longitude not finite or out of range')
    elif fix is FixStatus.UNKNOWN:
        issues.append(f'unknown NavSatStatus.status {status}')
    if fix is FixStatus.VALID and not _finite(alt):
        issues.append('altitude is not finite')
    cov_type = int(msg.position_covariance_type)
    covariance = None
    if cov_type != COVARIANCE_TYPE_UNKNOWN:
        covariance = [float(c) for c in msg.position_covariance]
        if len(covariance) != 9 or not _finite(*covariance):
            issues.append('position_covariance is malformed')
        elif any(v < 0 for v in _diag3(covariance)):
            issues.append('position_covariance has negative variance')
    return {
        'fix_status': fix.value,
        'navsat_status': status,
        'latitude_deg': lat,
        'longitude_deg': lon,
        'altitude_m': alt,
        'position_covariance_type': COVARIANCE_TYPE_NAMES.get(
            cov_type, str(cov_type)),
        # None means 'unknown' (not provided by the receiver)
        'position_covariance_m2': covariance,
    }


def _quat(q: Any) -> List[float]:
    return [q.x, q.y, q.z, q.w]


def _vec(v: Any) -> List[float]:
    return [v.x, v.y, v.z]


def _check_quaternion(q: List[float], name: str, issues: List[str]) -> None:
    if not _finite(*q):
        issues.append(f'{name} is not finite')
        return
    norm = math.sqrt(sum(c * c for c in q))
    if abs(norm - 1.0) > 0.01:
        issues.append(f'{name} is not normalized (|q|={norm:.4f})')


def summarize_imu(msg: Any, issues: List[str]) -> Dict[str, Any]:
    """Summarize a sensor_msgs/Imu."""
    orientation_provided = float(msg.orientation_covariance[0]) != -1.0
    q = _quat(msg.orientation)
    if orientation_provided:
        _check_quaternion(q, 'orientation', issues)
    w, a = _vec(msg.angular_velocity), _vec(msg.linear_acceleration)
    if not _finite(*w):
        issues.append('angular_velocity is not finite')
    if not _finite(*a):
        issues.append('linear_acceleration is not finite')
    return {
        'orientation_xyzw': q if orientation_provided else None,
        'angular_velocity_rad_s': w,
        'linear_acceleration_m_s2': a,
    }


def summarize_odometry(msg: Any, issues: List[str]) -> Dict[str, Any]:
    """Summarize a nav_msgs/Odometry."""
    p = _vec(msg.pose.pose.position)
    q = _quat(msg.pose.pose.orientation)
    if not _finite(*p):
        issues.append('pose.position is not finite')
    _check_quaternion(q, 'pose.orientation', issues)
    if not msg.child_frame_id:
        issues.append('child_frame_id is empty')
    return {
        'position_m': p,
        'orientation_xyzw': q,
        'linear_velocity_m_s': _vec(msg.twist.twist.linear),
        'angular_velocity_rad_s': _vec(msg.twist.twist.angular),
        'child_frame_id': msg.child_frame_id,
    }


def summarize_twist_cov(msg: Any, issues: List[str]) -> Dict[str, Any]:
    """Summarize a geometry_msgs/TwistWithCovarianceStamped."""
    lin = _vec(msg.twist.twist.linear)
    ang = _vec(msg.twist.twist.angular)
    if not _finite(*lin, *ang):
        issues.append('twist is not finite')
    return {'linear_m_s': lin, 'angular_rad_s': ang}


def summarize_mip_fix_info(msg: Any, issues: List[str]) -> Dict[str, Any]:
    """Summarize a microstrain_inertial_msgs/MipGnssFixInfo."""
    fix_type = int(msg.fix_type)
    name = MIP_FIX_TYPE_NAMES.get(fix_type, f'UNKNOWN({fix_type})')
    if fix_type not in MIP_FIX_TYPE_NAMES:
        issues.append(f'unknown fix_type {fix_type}')
    return {
        'fix_type': name,
        'num_sv': int(msg.num_sv),
        'sbas_used': bool(msg.fix_flags.sbas_used),
        'dgnss_used': bool(msg.fix_flags.dgnss_used),
    }


def summarize_mip_filter_status(msg: Any,
                                issues: List[str]) -> Dict[str, Any]:
    """
    Summarize a microstrain_inertial_msgs/MipFilterStatus.

    ``filter_state`` meaning depends on the device family (GX5/GQ7), so the
    raw value is returned. See the official message definition.
    """
    return {
        'filter_state': int(msg.filter_state),
        'dynamics_mode': int(msg.dynamics_mode),
    }


def summarize_human_readable_status(msg: Any,
                                    issues: List[str]) -> Dict[str, Any]:
    """
    Summarize a microstrain_inertial_msgs/HumanReadableStatus.

    Device identifiers (serial/lot numbers in ``device_info``) are
    intentionally not included in the summary.
    """
    return {
        'gnss_state': msg.gnss_state,
        'dual_antenna_fix_type': msg.dual_antenna_fix_type,
        'filter_state': msg.filter_state,
        'status_flags': list(msg.status_flags),
        'continuous_bit_flags': list(msg.continuous_bit_flags),
    }


def summarize_mip_aiding_status(msg: Any,
                                issues: List[str]) -> Dict[str, Any]:
    """Summarize microstrain_inertial_msgs/MipFilterGnssPositionAidingStatus."""
    status = msg.status
    return {
        'receiver_id': int(msg.receiver_id),
        'time_of_week_s': float(msg.time_of_week),
        'no_fix': bool(status.no_fix),
        'config_error': bool(status.config_error),
        'differential': bool(status.differential),
        'integer_fix': bool(status.integer_fix),
        'tight_coupling': bool(status.tight_coupling),
    }


SUMMARIZERS = {
    'sensor_msgs/msg/NavSatFix': summarize_navsatfix,
    'sensor_msgs/msg/Imu': summarize_imu,
    'nav_msgs/msg/Odometry': summarize_odometry,
    'geometry_msgs/msg/TwistWithCovarianceStamped': summarize_twist_cov,
    'microstrain_inertial_msgs/msg/MipGnssFixInfo': summarize_mip_fix_info,
    'microstrain_inertial_msgs/msg/MipFilterStatus':
        summarize_mip_filter_status,
    'microstrain_inertial_msgs/msg/HumanReadableStatus':
        summarize_human_readable_status,
    'microstrain_inertial_msgs/msg/MipFilterGnssPositionAidingStatus':
        summarize_mip_aiding_status,
}


def build_sample(topic_key: str, msg_type: str, msg: Any,
                 received_at_s: float, stale_after_s: float) -> Sample:
    """
    Validate ``msg`` and return a :class:`Sample`.

    Errors raised while reading the message are reported as issues instead
    of propagating, so a malformed message never breaks a subscriber.
    """
    issues: List[str] = []
    header = find_header(msg)
    stamp_s = check_header(header, received_at_s, stale_after_s, issues)
    frame_id = getattr(header, 'frame_id', '') if header is not None else ''
    if header is not None and not frame_id and msg_type.startswith(
            ('sensor_msgs/', 'nav_msgs/', 'geometry_msgs/')):
        issues.append('header.frame_id is empty')
    summarizer = SUMMARIZERS.get(msg_type)
    try:
        data = summarizer(msg, issues) if summarizer else {}
    except (AttributeError, TypeError, ValueError, IndexError) as exc:
        data = {}
        issues.append(f'malformed message: {exc}')
    return Sample(topic_key, stamp_s, frame_id, received_at_s, data, issues)
