# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
ROS2 integration tests against the MOCK robot (no hardware).

These tests need a sourced ROS2 environment. They are skipped (and reported
as skipped) when ``rclpy`` is not importable.
"""

import os
import random
import uuid

import pytest

rclpy = pytest.importorskip('rclpy')

# Isolate from other ROS2 traffic on the network before rclpy.init().
os.environ.setdefault('ROS_DOMAIN_ID', str(random.randint(100, 200)))
os.environ.setdefault('ROS_AUTOMATIC_DISCOVERY_RANGE', 'LOCALHOST')
os.environ.setdefault('ROS_LOCALHOST_ONLY', '1')

from oris_payload_sdk import (GNSS_TOPICS, OrisSession,  # noqa: E402,I100
                              ResultCode, SdkConfig, SERVICE_FUNCTIONS)
from oris_payload_sdk.examples.mock_robot import MockRobot  # noqa: E402
from oris_payload_sdk.gnss import load_message_type  # noqa: E402
from oris_payload_sdk.result import PhysicalCompletion  # noqa: E402


def microstrain_available():
    try:
        load_message_type('microstrain_inertial_msgs/msg/MipGnssFixInfo')
        return True
    except ImportError:
        return False


@pytest.fixture
def env(request):
    scenario = getattr(request, 'param', 'normal')
    config = SdkConfig(namespace='t_' + uuid.uuid4().hex[:8],
                       wait_for_service_timeout_s=3.0,
                       service_timeout_s=3.0)
    sdk = OrisSession(config, 'oris_sdk_test_client')
    mock = MockRobot(config, scenario, rate_scale=1.0)
    sdk.executor.add_node(mock)
    yield sdk, mock
    sdk.executor.remove_node(mock)
    mock.destroy_node()
    sdk.close()


def test_gnss_all_topics_received(env):
    sdk, mock = env
    monitor = sdk.gnss()
    sdk.spin_for(3.5)
    for st in monitor.status():
        spec = next(t for t in GNSS_TOPICS if t.key == st.key)
        if spec.is_vendor_type and not microstrain_available():
            assert st.code is ResultCode.UNSUPPORTED
            continue
        assert st.code is ResultCode.OK, (st.name, st.reason)
        assert st.count >= 2, st.name
        latest = monitor.latest(st.key)
        assert latest.valid and latest.frame_id
    fused = monitor.latest('ekf_llh_position')
    assert fused.data['fix_status'] == 'VALID'
    imu = next(s for s in monitor.status() if s.key == 'imu_data')
    # nominal 100 Hz; mock timing in a shared executor is approximate
    assert imu.observed_rate_hz > 30.0


@pytest.mark.parametrize('env,expected', [
    ('no_fix', 'NO_FIX'), ('invalid', 'INVALID')], indirect=['env'])
def test_gnss_fix_scenarios(env, expected):
    sdk, _ = env
    monitor = sdk.gnss(['gnss1_llh_position', 'ekf_llh_position'])
    sdk.spin_for(1.5)
    latest = monitor.latest('ekf_llh_position')
    assert latest.data['fix_status'] == expected and not latest.valid
    expected_code = {'NO_FIX': ResultCode.NOT_READY,
                     'INVALID': ResultCode.INVALID_ARGUMENT}[expected]
    assert all(s.code is expected_code for s in monitor.status())


@pytest.mark.parametrize('env', ['stale'], indirect=True)
def test_gnss_stale_data_detected(env):
    sdk, _ = env
    monitor = sdk.gnss(['imu_data'])
    sdk.spin_for(1.0)
    assert monitor.status()[0].code is ResultCode.STALE


def test_gnss_no_publisher_stays_not_ready():
    config = SdkConfig(namespace='nobody_' + uuid.uuid4().hex[:6])
    with OrisSession(config) as sdk:
        monitor = sdk.gnss(['imu_data'])
        sdk.spin_for(0.5)
        assert monitor.status()[0].code is ResultCode.NOT_READY
        assert monitor.latest('imu_data') is None


def test_dry_run_never_calls(env):
    sdk, mock = env
    for fn in SERVICE_FUNCTIONS:
        r = sdk.services.activate(fn.key)
        assert r.code is ResultCode.DRY_RUN and not r.accepted, r
    sdk.spin_for(0.2)
    assert mock.calls == []


def test_execute_non_physical_function(env):
    sdk, mock = env
    r = sdk.services.activate('bag_recorder', execute=True)
    assert r.ok and r.physical_completion is PhysicalCompletion.NOT_REPORTED
    r = sdk.services.deactivate('bag_recorder', execute=True)
    assert r.ok
    assert mock.calls == ['bag_recorder.activate',
                          'bag_recorder.deactivate']


def test_physical_function_requires_operator_approval(env):
    sdk, mock = env
    for key in ('solution_map', 'solution_mapping', 'solution_gps',
                'gremsy_box'):
        r = sdk.services.activate(key, execute=True)
        assert r.code is ResultCode.REJECTED_BY_POLICY, r
    assert mock.calls == []
    r = sdk.services.activate('gremsy_box', execute=True,
                              operator_approved=True)
    assert r.ok and mock.calls == ['gremsy_box.activate']
    # deactivation (towards a safe state) needs no approval
    assert sdk.services.deactivate('gremsy_box', execute=True).ok


@pytest.mark.parametrize('env', ['partial'], indirect=True)
def test_unavailable_service(env):
    sdk, mock = env
    sdk.config.wait_for_service_timeout_s = 0.5
    r = sdk.services.activate('bag_recorder', execute=True)
    assert r.code is ResultCode.UNAVAILABLE and not r.accepted
    assert mock.calls == []


def test_invalid_function_name(env):
    sdk, _ = env
    r = sdk.services.activate('format_disk', execute=True)
    assert r.code is ResultCode.INVALID_ARGUMENT


def test_endpoint_discovery(env):
    sdk, _ = env
    results = sdk.check_endpoints(1.5)
    assert len(results) == 9 + 12
    for r in results:
        vendor = r.expected_type.startswith('microstrain_inertial_msgs')
        if vendor and not microstrain_available():
            assert r.code is not ResultCode.OK
        else:
            assert r.code is ResultCode.OK, (r.name, r.message)
