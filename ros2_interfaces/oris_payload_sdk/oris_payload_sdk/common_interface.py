# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
Multi-platform common interface (logical specification IF-01..IF-10).

This module provides the *logical* data model of the common interface for
multi-model legged robots, a reference request validator and an abstract
platform adapter. It does NOT contain any robot specific control,
locomotion, localization or planning implementation. A platform vendor or
integrator implements :class:`PlatformAdapter` on top of the robot's own
SDK. :class:`MockPlatformAdapter` is an in-memory simulation used for
examples and tests only; it does not move any robot.

Conventions (TC-02): body frame x forward, y left, z up (REP-103);
linear velocity in m/s, angular velocity in rad/s, time in seconds.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
import math
from typing import Dict, FrozenSet, Optional, Tuple

from .result import ResultCode

SPEC_VERSION = '1.0'


@dataclass(frozen=True)
class InterfaceSpec:
    """Logical interface entry of the common interface specification."""

    interface_id: str
    name: str
    direction: str
    kind: str
    payload: str
    recommended_ros2_type: str


#: IF-01..IF-10. ``recommended_ros2_type`` is a recommended mapping to
#: standard ROS2 types, not a statement of an implemented endpoint.
INTERFACES: Tuple[InterfaceSpec, ...] = (
    InterfaceSpec('IF-01', 'get_capabilities', 'client -> robot',
                  'query/response',
                  'robot_id -> supported axes, sensor types, modes, '
                  'velocity limits, spec version', '(service, TBD)'),
    InterfaceSpec('IF-02', 'robot_state', 'robot -> client', 'publish',
                  'stamp, mode, ready, fault, battery, motion_state',
                  '(message, TBD)'),
    InterfaceSpec('IF-03', 'odometry', 'robot -> client', 'publish',
                  'pose, twist, covariance, frame_id',
                  'nav_msgs/msg/Odometry'),
    InterfaceSpec('IF-04', 'imu', 'sensor -> client', 'publish',
                  'orientation, angular_velocity, linear_acceleration, '
                  'validity', 'sensor_msgs/msg/Imu'),
    InterfaceSpec('IF-05', 'point_cloud', 'sensor -> client', 'publish',
                  'stamp, frame_id, XYZ, optional intensity',
                  'sensor_msgs/msg/PointCloud2'),
    InterfaceSpec('IF-06', 'velocity_command', 'client -> robot',
                  'command', 'vx, vy, wz, stamp, sequence, valid_for',
                  'geometry_msgs/msg/TwistStamped (+ sequence, valid_for)'),
    InterfaceSpec('IF-07', 'stop', 'client -> robot', 'request/response',
                  'request_id, reason -> accepted, error_code',
                  '(service, TBD)'),
    InterfaceSpec('IF-08', 'set_mode', 'client -> robot',
                  'request/response',
                  'request_id, target_mode -> accepted, current_mode, '
                  'error_code', '(service, TBD)'),
    InterfaceSpec('IF-09', 'navigate_to_pose', 'application -> autonomy',
                  'goal', 'goal_id, target_pose, frame_id -> progress, '
                  'result, cancel', 'nav2_msgs/action/NavigateToPose'),
    InterfaceSpec('IF-10', 'localization', 'estimator -> client',
                  'publish', 'map pose, covariance, tracking_state',
                  'geometry_msgs/msg/PoseWithCovarianceStamped'),
)

AXES = ('vx', 'vy', 'wz')


class RobotMode(str, Enum):
    """Operating state of the robot (common interface state codes)."""

    NOT_READY = 'NOT_READY'
    READY = 'READY'
    MOVING = 'MOVING'
    STOPPED = 'STOPPED'
    FAULT = 'FAULT'


@dataclass(frozen=True)
class Capabilities:
    """IF-01 response."""

    robot_id: str
    supported_axes: FrozenSet[str]
    sensor_types: Tuple[str, ...]
    modes: Tuple[str, ...]
    max_vx_m_s: float
    max_vy_m_s: float
    max_wz_rad_s: float
    spec_version: str = SPEC_VERSION

    def limit(self, axis: str) -> float:
        """Return the absolute limit of ``axis``."""
        return {'vx': self.max_vx_m_s, 'vy': self.max_vy_m_s,
                'wz': self.max_wz_rad_s}[axis]

    def supports(self, feature: str) -> bool:
        """Return True if an axis, sensor type or mode is supported."""
        return (feature in self.supported_axes
                or feature in self.sensor_types or feature in self.modes)


@dataclass
class RobotState:
    """IF-02 message."""

    stamp_s: float
    mode: RobotMode
    ready: bool
    fault: bool
    battery_ratio: Optional[float]
    motion_state: Dict[str, float] = field(default_factory=dict)
    current_mode: str = ''


@dataclass(frozen=True)
class VelocityCommand:
    """IF-06 command (body frame)."""

    vx: float
    vy: float
    wz: float
    stamp_s: float
    sequence: int
    valid_for_s: float

    def value(self, axis: str) -> float:
        """Return the commanded value of ``axis``."""
        return getattr(self, axis)


@dataclass(frozen=True)
class CommandResponse:
    """Response of IF-06/07/08 requests."""

    accepted: bool
    code: ResultCode
    message: str = ''
    current_mode: Optional[str] = None


def _reject(code: ResultCode, message: str,
            mode: Optional[str] = None) -> CommandResponse:
    return CommandResponse(False, code, message, mode)


class CommandGate:
    """
    Reference validator for IF-06 velocity commands.

    Checks, in order: robot state, argument format, supported axes, limits,
    expiry (``valid_for``) and sequence ordering. Only commands that pass
    every check are forwarded by an adapter to the platform SDK.
    """

    #: Tolerated clock offset for stamps in the future (seconds).
    future_tolerance_s = 0.1

    def __init__(self, capabilities: Capabilities):
        self.capabilities = capabilities
        self.last_sequence: Optional[int] = None

    def check(self, cmd: VelocityCommand, now_s: float,
              state: RobotState) -> CommandResponse:
        """Validate ``cmd``; update the sequence on acceptance."""
        if state.fault or state.mode == RobotMode.FAULT:
            return _reject(ResultCode.NOT_READY,
                           'robot is in FAULT; motion commands are blocked')
        if state.mode == RobotMode.NOT_READY or not state.ready:
            return _reject(ResultCode.NOT_READY, 'robot is not ready')
        values = (cmd.vx, cmd.vy, cmd.wz, cmd.stamp_s, cmd.valid_for_s)
        if not all(isinstance(v, (int, float)) and math.isfinite(v)
                   for v in values):
            return _reject(ResultCode.INVALID_ARGUMENT,
                           'non-finite command field')
        if not isinstance(cmd.sequence, int) or \
                isinstance(cmd.sequence, bool) or cmd.sequence < 0:
            return _reject(ResultCode.INVALID_ARGUMENT,
                           'sequence must be a non-negative integer')
        if cmd.valid_for_s <= 0:
            return _reject(ResultCode.INVALID_ARGUMENT,
                           'valid_for must be positive')
        for axis in AXES:
            if cmd.value(axis) != 0.0 and \
                    axis not in self.capabilities.supported_axes:
                return _reject(ResultCode.UNSUPPORTED,
                               f'axis {axis} is not supported')
        for axis in AXES:
            value = cmd.value(axis)
            if abs(value) > self.capabilities.limit(axis):
                return _reject(ResultCode.INVALID_ARGUMENT,
                               f'{axis}={value} exceeds limit '
                               f'{self.capabilities.limit(axis)}')
        if cmd.stamp_s > now_s + self.future_tolerance_s:
            return _reject(ResultCode.INVALID_ARGUMENT,
                           'command stamp is in the future')
        if now_s - cmd.stamp_s > cmd.valid_for_s:
            return _reject(ResultCode.STALE, 'command expired')
        if self.last_sequence is not None and \
                cmd.sequence <= self.last_sequence:
            return _reject(ResultCode.STALE,
                           f'sequence {cmd.sequence} is duplicated or out '
                           f'of order (last {self.last_sequence})')
        self.last_sequence = cmd.sequence
        return CommandResponse(True, ResultCode.OK)


class PlatformAdapter(ABC):
    """Abstract adapter between the common interface and a robot SDK."""

    @abstractmethod
    def get_capabilities(self) -> Capabilities:
        """IF-01."""

    @abstractmethod
    def get_state(self, now_s: float) -> RobotState:
        """IF-02."""

    @abstractmethod
    def send_velocity(self, cmd: VelocityCommand,
                      now_s: float) -> CommandResponse:
        """IF-06."""

    @abstractmethod
    def stop(self, request_id: str, reason: str,
             now_s: float) -> CommandResponse:
        """IF-07."""

    @abstractmethod
    def set_mode(self, request_id: str, target_mode: str,
                 now_s: float) -> CommandResponse:
        """IF-08."""


class MockPlatformAdapter(PlatformAdapter):
    """
    In-memory simulation of a platform (no hardware, no motion).

    Accepted velocity commands are only stored. When the last accepted
    command expires, the mock switches to STOPPED, emulating the platform
    side safety behaviour required by TC-05.
    """

    def __init__(self, capabilities: Capabilities, ready: bool = True):
        self._caps = capabilities
        self._gate = CommandGate(capabilities)
        self._mode = RobotMode.READY if ready else RobotMode.NOT_READY
        self._current_mode = capabilities.modes[0] if capabilities.modes \
            else ''
        self._last_cmd: Optional[VelocityCommand] = None
        self.forwarded = []  # commands that would reach the platform SDK

    def get_capabilities(self) -> Capabilities:
        """Return the configured capabilities."""
        return self._caps

    def _expire(self, now_s: float) -> None:
        cmd = self._last_cmd
        if self._mode == RobotMode.MOVING and cmd is not None and \
                now_s - cmd.stamp_s > cmd.valid_for_s:
            self._mode = RobotMode.STOPPED
            self._last_cmd = None

    def get_state(self, now_s: float) -> RobotState:
        """Return the simulated state."""
        self._expire(now_s)
        cmd = self._last_cmd
        motion = ({a: cmd.value(a) for a in AXES} if cmd is not None
                  and self._mode == RobotMode.MOVING
                  else {a: 0.0 for a in AXES})
        return RobotState(
            now_s, self._mode,
            ready=self._mode in (RobotMode.READY, RobotMode.MOVING,
                                 RobotMode.STOPPED),
            fault=self._mode == RobotMode.FAULT, battery_ratio=None,
            motion_state=motion, current_mode=self._current_mode)

    def send_velocity(self, cmd: VelocityCommand,
                      now_s: float) -> CommandResponse:
        """Validate and (in simulation) apply a velocity command."""
        response = self._gate.check(cmd, now_s, self.get_state(now_s))
        if response.accepted:
            self.forwarded.append(cmd)
            self._last_cmd = cmd
            self._mode = RobotMode.MOVING
        return response

    def stop(self, request_id: str, reason: str,
             now_s: float) -> CommandResponse:
        """Stop (always accepted unless in FAULT, which is already safe)."""
        if not request_id:
            return _reject(ResultCode.INVALID_ARGUMENT, 'empty request_id')
        self._last_cmd = None
        if self._mode != RobotMode.FAULT:
            self._mode = RobotMode.STOPPED
        return CommandResponse(True, ResultCode.OK, reason,
                               self._current_mode)

    def set_mode(self, request_id: str, target_mode: str,
                 now_s: float) -> CommandResponse:
        """Change the logical operating mode."""
        if not request_id or not target_mode:
            return _reject(ResultCode.INVALID_ARGUMENT,
                           'request_id and target_mode are required',
                           self._current_mode)
        if target_mode not in self._caps.modes:
            return _reject(ResultCode.UNSUPPORTED,
                           f'mode {target_mode!r} is not supported',
                           self._current_mode)
        if self._mode == RobotMode.FAULT:
            return _reject(ResultCode.NOT_READY, 'robot is in FAULT',
                           self._current_mode)
        self._current_mode = target_mode
        return CommandResponse(True, ResultCode.OK, '', self._current_mode)

    def inject_fault(self) -> None:
        """Simulate a fault (test helper)."""
        self._mode = RobotMode.FAULT
        self._last_cmd = None
