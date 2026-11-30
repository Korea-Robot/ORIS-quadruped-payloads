# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""Common interface TC-01/02/04/05/06 on mock adapters (simulation only)."""

import math

from oris_payload_sdk.common_interface import (Capabilities, CommandGate,
                                               INTERFACES,
                                               MockPlatformAdapter,
                                               RobotMode, VelocityCommand)
from oris_payload_sdk.result import ResultCode
import pytest

T = 50.0
OMNI = Capabilities('mock-omni', frozenset({'vx', 'vy', 'wz'}),
                    ('imu', 'lidar'), ('idle', 'walk'), 1.0, 0.5, 1.0)
DIFF = Capabilities('mock-diff', frozenset({'vx', 'wz'}), ('imu',),
                    ('idle',), 0.8, 0.0, 0.8)


def cmd(vx=0.0, vy=0.0, wz=0.0, stamp=T, seq=1, valid=0.5):
    return VelocityCommand(vx, vy, wz, stamp, seq, valid)


def test_interface_table_has_if01_to_if10():
    assert [i.interface_id for i in INTERFACES] == \
        [f'IF-{n:02d}' for n in range(1, 11)]


def test_tc01_capabilities_and_unsupported_features():
    a = MockPlatformAdapter(DIFF)
    caps = a.get_capabilities()
    assert caps.spec_version and caps.robot_id == 'mock-diff'
    assert caps.supports('vx') and not caps.supports('vy')
    assert not caps.supports('lidar')


def test_tc02_units_and_sign_conventions_preserved():
    a = MockPlatformAdapter(OMNI)
    assert a.send_velocity(cmd(vx=-0.4, vy=0.2, wz=-0.7), T).accepted
    state = a.get_state(T)
    assert state.mode is RobotMode.MOVING
    assert state.motion_state == {'vx': -0.4, 'vy': 0.2, 'wz': -0.7}


@pytest.mark.parametrize('command,code', [
    (cmd(vx=1.5), ResultCode.INVALID_ARGUMENT),
    (cmd(wz=-1.01), ResultCode.INVALID_ARGUMENT),
    (cmd(vx=math.nan), ResultCode.INVALID_ARGUMENT),
    (cmd(valid=0.0), ResultCode.INVALID_ARGUMENT),
    (cmd(seq=-1), ResultCode.INVALID_ARGUMENT),
    (cmd(stamp=T + 1.0), ResultCode.INVALID_ARGUMENT),
    (cmd(stamp=T - 1.0), ResultCode.STALE),
])
def test_tc04_invalid_commands_rejected_and_not_forwarded(command, code):
    a = MockPlatformAdapter(OMNI)
    r = a.send_velocity(command, T)
    assert not r.accepted and r.code is code
    assert a.forwarded == []


def test_tc04_unsupported_axis_checked_before_limits():
    a = MockPlatformAdapter(DIFF)
    r = a.send_velocity(cmd(vx=5.0, vy=0.1), T)
    assert r.code is ResultCode.UNSUPPORTED
    assert a.send_velocity(cmd(seq=True), T).code is \
        ResultCode.INVALID_ARGUMENT


def test_tc04_valid_command_forwarded():
    a = MockPlatformAdapter(OMNI)
    assert a.send_velocity(cmd(vx=0.3), T).code is ResultCode.OK
    assert len(a.forwarded) == 1


def test_tc04_sequence_duplicate_and_reorder():
    gate = CommandGate(OMNI)
    state = MockPlatformAdapter(OMNI).get_state(T)
    assert gate.check(cmd(seq=5), T, state).accepted
    assert gate.check(cmd(seq=5), T, state).code is ResultCode.STALE
    assert gate.check(cmd(seq=4), T, state).code is ResultCode.STALE
    assert gate.check(cmd(seq=6), T, state).accepted


def test_tc04_not_ready_and_fault_block_motion():
    a = MockPlatformAdapter(OMNI, ready=False)
    assert a.send_velocity(cmd(vx=0.1), T).code is ResultCode.NOT_READY
    b = MockPlatformAdapter(OMNI)
    b.inject_fault()
    assert b.send_velocity(cmd(vx=0.1), T).code is ResultCode.NOT_READY
    assert b.set_mode('r', 'walk', T).code is ResultCode.NOT_READY
    assert b.forwarded == []


def test_tc05_stop_and_command_expiry():
    a = MockPlatformAdapter(OMNI)
    a.send_velocity(cmd(vx=0.3, seq=1), T)
    r = a.stop('req-1', 'operator', T)
    assert r.accepted and a.get_state(T).mode is RobotMode.STOPPED
    assert a.get_state(T).motion_state['vx'] == 0.0
    # communication loss: no new command => mock stops after valid_for
    a.send_velocity(cmd(vx=0.3, seq=2), T)
    assert a.get_state(T + 0.4).mode is RobotMode.MOVING
    assert a.get_state(T + 0.6).mode is RobotMode.STOPPED
    assert a.stop('', 'x', T).code is ResultCode.INVALID_ARGUMENT


def test_set_mode():
    a = MockPlatformAdapter(OMNI)
    r = a.set_mode('r1', 'walk', T)
    assert r.accepted and r.current_mode == 'walk'
    r = a.set_mode('r2', 'fly', T)
    assert r.code is ResultCode.UNSUPPORTED and r.current_mode == 'walk'
    assert a.set_mode('', 'walk', T).code is ResultCode.INVALID_ARGUMENT


@pytest.mark.parametrize('caps', [OMNI, DIFF])
def test_tc06_same_interface_across_adapters(caps):
    """The same client code works unchanged with different platforms."""
    a = MockPlatformAdapter(caps)
    assert a.send_velocity(cmd(vx=0.2, seq=1), T).accepted
    lateral = a.send_velocity(cmd(vy=0.2, seq=2), T)
    expected = ResultCode.OK if 'vy' in caps.supported_axes \
        else ResultCode.UNSUPPORTED
    assert lateral.code is expected
    assert a.stop('r', 'done', T).accepted
