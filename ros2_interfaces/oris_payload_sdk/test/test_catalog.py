# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""Catalog must match the published interface specification exactly."""

from oris_payload_sdk.catalog import (get_service_function, get_topic,
                                      GNSS_TOPICS, resolve_name,
                                      SERVICE_FUNCTIONS)
import pytest

# Transcribed independently from the GNSS interface specification table.
EXPECTED_TOPICS = [
    ('/gnss/gnss_1/llh_position', 2, 'sensor_msgs/msg/NavSatFix'),
    ('/gnss/ekf/llh_position', 10, 'sensor_msgs/msg/NavSatFix'),
    ('/gnss/ekf/odometry_earth', 10, 'nav_msgs/msg/Odometry'),
    ('/gnss/gnss_1/velocity', 2,
     'geometry_msgs/msg/TwistWithCovarianceStamped'),
    ('/gnss/imu/data', 100, 'sensor_msgs/msg/Imu'),
    ('/gnss/mip/gnss_1/fix_info', 2,
     'microstrain_inertial_msgs/msg/MipGnssFixInfo'),
    ('/gnss/mip/ekf/status', 1,
     'microstrain_inertial_msgs/msg/MipFilterStatus'),
    ('/gnss/ekf/status', 1,
     'microstrain_inertial_msgs/msg/HumanReadableStatus'),
    ('/gnss/mip/ekf/gnss_position_aiding_status', 1,
     'microstrain_inertial_msgs/msg/MipFilterGnssPositionAidingStatus'),
]

EXPECTED_SERVICES = {
    'solution_map': '/argus_mission_runner/{}_solution_map',
    'solution_mapping': '/argus_mission_runner/{}_solution_mapping',
    'solution_gps': '/argus_mission_runner/{}_solution_gps',
    'device_manager': '/argus_builtin_runner/{}_device_manager',
    'bag_recorder': '/argus_builtin_runner/{}_bag_recorder',
    'gremsy_box': '/argus_builtin_runner/{}_gremsy_box',
}


def test_nine_gnss_topics_match_spec():
    assert len(GNSS_TOPICS) == 9
    actual = [(t.name, t.rate_hz, t.msg_type) for t in GNSS_TOPICS]
    assert actual == [(n, float(r), m) for n, r, m in EXPECTED_TOPICS]
    assert len({t.key for t in GNSS_TOPICS}) == 9


def test_six_service_functions_match_spec():
    assert len(SERVICE_FUNCTIONS) == 6
    for fn in SERVICE_FUNCTIONS:
        pattern = EXPECTED_SERVICES[fn.key]
        assert fn.activate == pattern.format('activate')
        assert fn.deactivate == pattern.format('deactivate')
        assert fn.srv_type == 'std_srvs/srv/Empty'


def test_physical_effect_classification():
    physical = {f.key for f in SERVICE_FUNCTIONS if f.physical_effect}
    assert physical == {'solution_map', 'solution_mapping', 'solution_gps',
                        'gremsy_box'}


def test_vendor_types_are_microstrain_only():
    vendor = [t.key for t in GNSS_TOPICS if t.is_vendor_type]
    assert len(vendor) == 4


@pytest.mark.parametrize('ns,expected', [
    ('', '/gnss/imu/data'), ('/', '/gnss/imu/data'),
    ('robot1', '/robot1/gnss/imu/data'),
    ('/fleet/robot_2/', '/fleet/robot_2/gnss/imu/data'),
])
def test_resolve_name(ns, expected):
    assert resolve_name(ns, '/gnss/imu/data') == expected


@pytest.mark.parametrize('ns', ['1robot', 'ro-bot', 'a//b', 'a b'])
def test_resolve_name_rejects_invalid_namespace(ns):
    with pytest.raises(ValueError):
        resolve_name(ns, '/gnss/imu/data')


def test_resolve_name_requires_absolute():
    with pytest.raises(ValueError):
        resolve_name('', 'gnss/imu/data')


def test_lookup_errors_list_choices():
    with pytest.raises(KeyError, match='choices'):
        get_topic('nope')
    with pytest.raises(KeyError, match='choices'):
        get_service_function('nope')
    with pytest.raises(ValueError):
        get_service_function('bag_recorder').endpoint('start')
