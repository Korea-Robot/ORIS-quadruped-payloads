# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
Example: multi-platform common interface with mock adapters (no ROS).

    ros2 run oris_payload_sdk common_interface_example

Two simulated platforms with different capabilities are driven through the
same logical interface (IF-01/02/06/07/08). Nothing is sent to a robot.
"""

import sys

from oris_payload_sdk.common_interface import (Capabilities,
                                               MockPlatformAdapter,
                                               PlatformAdapter,
                                               VelocityCommand)


def exercise(adapter: PlatformAdapter) -> None:
    """Run the same request sequence against any adapter."""
    caps = adapter.get_capabilities()
    print(f'== {caps.robot_id}: axes={sorted(caps.supported_axes)} '
          f'modes={caps.modes} spec={caps.spec_version}')
    t = 100.0
    requests = [
        ('forward 0.3 m/s', VelocityCommand(0.3, 0.0, 0.0, t, 1, 0.5)),
        ('lateral 0.2 m/s', VelocityCommand(0.0, 0.2, 0.0, t, 2, 0.5)),
        ('too fast', VelocityCommand(9.0, 0.0, 0.0, t, 3, 0.5)),
        ('duplicate seq', VelocityCommand(0.1, 0.0, 0.0, t, 1, 0.5)),
        ('expired', VelocityCommand(0.1, 0.0, 0.0, t - 2.0, 4, 0.5)),
    ]
    for label, cmd in requests:
        r = adapter.send_velocity(cmd, t)
        print(f'  {label:<16} -> {r.code.value:<16} {r.message}')
    print('  set_mode walk    ->',
          adapter.set_mode('req-1', 'walk', t).code.value)
    print('  set_mode fly     ->',
          adapter.set_mode('req-2', 'fly', t).code.value)
    print('  state after 1 s  ->', adapter.get_state(t + 1.0).mode.value,
          '(expired command => stopped)')
    print('  stop             ->',
          adapter.stop('req-3', 'example', t + 1.0).code.value)


def main() -> int:
    """Run the example."""
    omni = Capabilities('mock-omni', frozenset({'vx', 'vy', 'wz'}),
                        ('imu', 'lidar', 'gnss'), ('idle', 'stand', 'walk'),
                        1.0, 0.5, 1.0)
    diff = Capabilities('mock-diff', frozenset({'vx', 'wz'}),
                        ('imu',), ('idle', 'walk'), 0.8, 0.0, 0.8)
    for caps in (omni, diff):
        exercise(MockPlatformAdapter(caps))
    return 0


if __name__ == '__main__':
    sys.exit(main())
