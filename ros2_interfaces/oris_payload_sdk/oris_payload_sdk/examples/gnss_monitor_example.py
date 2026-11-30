# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
Example: subscribe to the 9 GNSS/INS topics (read-only).

    ros2 run oris_payload_sdk gnss_monitor_example --duration 5

Shows how to: receive validated samples via a callback, read the latest
sample, detect unsupported (not installed) message types, missing topics,
stale data and invalid fixes.
"""

import argparse
import sys

from oris_payload_sdk import FixStatus, OrisSession, ResultCode, SdkConfig


def main(argv=None) -> int:
    """Run the example."""
    parser = argparse.ArgumentParser()
    parser.add_argument('--duration', type=float, default=5.0)
    parser.add_argument('--config')
    args, _ = parser.parse_known_args(argv)

    def on_sample(sample):
        # Called for every received message, already validated.
        if not sample.valid:
            print(f'[WARN] {sample.topic_key}: {"; ".join(sample.issues)}')

    with OrisSession(SdkConfig.load(args.config)) as sdk:
        monitor = sdk.gnss(callback=on_sample)
        for status in monitor.unsupported():
            print(f'[UNSUPPORTED] {status.name}: {status.reason}')
        sdk.spin_for(args.duration)

        fused = monitor.latest('ekf_llh_position')
        if fused is None:
            print('No fused position received (robot offline or topic '
                  'not published).')
        elif fused.data.get('fix_status') == FixStatus.VALID.value:
            d = fused.data
            print(f'Fused position: lat={d["latitude_deg"]:.7f} '
                  f'lon={d["longitude_deg"]:.7f} '
                  f'alt={d["altitude_m"]:.2f} m (age {fused.age_s:.3f} s)')
        else:
            print(f'Fused position not usable: {fused.data.get("fix_status")}'
                  f' {fused.issues}')

        for st in monitor.status():
            rate = st.observed_rate_hz
            print(f'{st.code.value:<17} {st.name:<45} '
                  f'{rate if rate is None else round(rate, 1)}/'
                  f'{st.nominal_rate_hz:g} Hz')
        healthy = all(s.code == ResultCode.OK for s in monitor.status())
    return 0 if healthy else 1


if __name__ == '__main__':
    sys.exit(main())
