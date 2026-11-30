# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""TC-03: timestamp, frame_id and data validity (no ROS needed)."""

import math
from types import SimpleNamespace as NS

from oris_payload_sdk.validation import (build_sample, classify_navsat_fix,
                                         FixStatus)
import pytest

NOW = 1000.0


def header(stamp=NOW - 0.1, frame='gnss_link'):
    sec = int(stamp)
    return NS(stamp=NS(sec=sec, nanosec=int(round((stamp - sec) * 1e9))),
              frame_id=frame)


def navsat(status=0, lat=37.0, lon=127.0, alt=10.0, cov_type=2,
           cov=(1, 0, 0, 0, 1, 0, 0, 0, 4), **hkw):
    return NS(header=header(**hkw), status=NS(status=status), latitude=lat,
              longitude=lon, altitude=alt, position_covariance=list(cov),
              position_covariance_type=cov_type)


def vec(x=0.0, y=0.0, z=0.0):
    return NS(x=x, y=y, z=z)


def quat(x=0.0, y=0.0, z=0.0, w=1.0):
    return NS(x=x, y=y, z=z, w=w)


def sample(msg, msg_type='sensor_msgs/msg/NavSatFix'):
    return build_sample('k', msg_type, msg, NOW, 2.0)


@pytest.mark.parametrize('status,lat,lon,expected', [
    (0, 37.0, 127.0, FixStatus.VALID),
    (1, 37.0, 127.0, FixStatus.VALID),
    (2, -90.0, 180.0, FixStatus.VALID),
    (-1, 37.0, 127.0, FixStatus.NO_FIX),
    (0, math.nan, 127.0, FixStatus.INVALID),
    (0, 91.0, 127.0, FixStatus.INVALID),
    (0, 37.0, 181.0, FixStatus.INVALID),
    (7, 37.0, 127.0, FixStatus.UNKNOWN),
])
def test_classify_fix(status, lat, lon, expected):
    assert classify_navsat_fix(status, lat, lon) is expected


def test_valid_navsatfix():
    s = sample(navsat())
    assert s.valid, s.issues
    assert s.data['fix_status'] == 'VALID'
    assert s.data['position_covariance_type'] == 'DIAGONAL_KNOWN'
    assert s.frame_id == 'gnss_link'
    assert s.age_s == pytest.approx(0.1, abs=1e-6)


def test_unknown_covariance_reported_as_none():
    s = sample(navsat(cov_type=0))
    assert s.valid and s.data['position_covariance_m2'] is None
    assert s.data['position_covariance_type'] == 'UNKNOWN'


def test_negative_variance_is_invalid():
    s = sample(navsat(cov=(-1, 0, 0, 0, 1, 0, 0, 0, 1)))
    assert not s.valid


def test_no_fix_is_reported_without_crash():
    s = sample(navsat(status=-1, lat=math.nan, lon=math.nan))
    assert s.data['fix_status'] == 'NO_FIX'
    assert not s.valid  # a sample without fix must not be used as position


def test_nan_position_invalid():
    s = sample(navsat(lat=math.nan))
    assert s.data['fix_status'] == 'INVALID' and not s.valid


def test_stale_and_future_and_zero_stamp():
    assert any(i.startswith('STALE') for i in
               sample(navsat(stamp=NOW - 5)).issues)
    assert any('future' in i for i in sample(navsat(stamp=NOW + 5)).issues)
    assert any('zero' in i for i in sample(navsat(stamp=0.0)).issues)


def test_empty_frame_id():
    assert 'header.frame_id is empty' in sample(navsat(frame='')).issues


def test_imu():
    msg = NS(header=header(frame='imu_link'), orientation=quat(),
             orientation_covariance=[0.0] * 9, angular_velocity=vec(),
             linear_acceleration=vec(z=9.81))
    assert sample(msg, 'sensor_msgs/msg/Imu').valid
    msg.orientation = quat(w=2.0)
    assert not sample(msg, 'sensor_msgs/msg/Imu').valid
    # orientation not provided (cov[0] == -1) => not checked
    msg.orientation_covariance = [-1.0] + [0.0] * 8
    s = sample(msg, 'sensor_msgs/msg/Imu')
    assert s.valid and s.data['orientation_xyzw'] is None
    msg.angular_velocity = vec(x=math.inf)
    assert not sample(msg, 'sensor_msgs/msg/Imu').valid


def test_odometry_and_twist():
    pose = NS(pose=NS(position=vec(6378137.0), orientation=quat()))
    twist = NS(twist=NS(linear=vec(), angular=vec()))
    odom = NS(header=header(frame='earth'), child_frame_id='base_link',
              pose=pose, twist=twist)
    assert sample(odom, 'nav_msgs/msg/Odometry').valid
    odom.child_frame_id = ''
    assert not sample(odom, 'nav_msgs/msg/Odometry').valid
    tw = NS(header=header(), twist=twist)
    t = 'geometry_msgs/msg/TwistWithCovarianceStamped'
    assert sample(tw, t).valid


def test_microstrain_summaries_use_nested_mip_header():
    mip_header = NS(header=header())
    fix = NS(header=mip_header, fix_type=6, num_sv=20,
             fix_flags=NS(sbas_used=False, dgnss_used=True))
    s = sample(fix, 'microstrain_inertial_msgs/msg/MipGnssFixInfo')
    assert s.valid and s.data['fix_type'] == 'FIX_RTK_FIXED'
    fix.fix_type = 42
    s = sample(fix, 'microstrain_inertial_msgs/msg/MipGnssFixInfo')
    assert not s.valid


def test_human_readable_status_excludes_device_identifiers():
    msg = NS(header=header(), device_info=NS(serial_number='SECRET'),
             gnss_state='3D Fix', dual_antenna_fix_type='None',
             filter_state='Full Nav', status_flags=[],
             continuous_bit_flags=[])
    s = sample(msg, 'microstrain_inertial_msgs/msg/HumanReadableStatus')
    assert s.valid and 'SECRET' not in repr(s.data)


def test_malformed_message_does_not_raise():
    s = sample(NS(header=header()), 'sensor_msgs/msg/NavSatFix')
    assert any(i.startswith('malformed') for i in s.issues)


def test_missing_header():
    s = sample(NS(), 'sensor_msgs/msg/NavSatFix')
    assert 'missing header' in s.issues
