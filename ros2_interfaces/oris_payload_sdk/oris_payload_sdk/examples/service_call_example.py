# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
Example: service function calls with the safety policy.

    ros2 run oris_payload_sdk service_call_example            # dry-run only
    ros2 run oris_payload_sdk service_call_example --execute  # calls the
                                                   # non-motion functions

Even with ``--execute`` this example never approves functions that may
cause motion (autonomous driving, mapping, gimbal); it demonstrates that
they are rejected without operator approval.
"""

import argparse
import sys

from oris_payload_sdk import OrisSession, ResultCode, SdkConfig
from oris_payload_sdk import SERVICE_FUNCTIONS


def main(argv=None) -> int:
    """Run the example."""
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true',
                        help='call non-motion functions for real')
    parser.add_argument('--config')
    args, _ = parser.parse_known_args(argv)

    failures = 0
    with OrisSession(SdkConfig.load(args.config)) as sdk:
        for fn in SERVICE_FUNCTIONS:
            # operator_approved is deliberately never set here.
            result = sdk.services.activate(fn.key, execute=args.execute)
            print(f'{fn.key:<17} activate -> {result.code.value:<18} '
                  f'accepted={result.accepted} '
                  f'physical={result.physical_completion.value}')
            print(f'{"":<17} {result.message}')
            if result.code in (ResultCode.UNAVAILABLE, ResultCode.TIMEOUT,
                               ResultCode.INTERNAL_ERROR,
                               ResultCode.UNSUPPORTED):
                failures += 1
            if result.ok:
                # Accepted != physically completed: verify via state
                # topics before relying on it, then deactivate again.
                print(f'{"":<17} deactivate -> ' + sdk.services.deactivate(
                    fn.key, execute=True).code.value)
        # Invalid argument handling
        print('unknown function ->',
              sdk.services.activate('no_such_function').code.value)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
