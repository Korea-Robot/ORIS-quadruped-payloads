# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
Command line tool ``oris_sdk``.

Sub-commands::

    list                       print the endpoint catalog (no ROS needed)
    check                      read-only discovery of the 15 endpoints
    gnss                       read-only GNSS/INS monitor
    call FUNCTION ACTION       service call (dry-run by default)
"""

import argparse
from dataclasses import asdict
import json
import sys
from typing import List, Optional

from .catalog import GNSS_TOPICS, SERVICE_FUNCTIONS, SERVICES_BY_KEY
from .config import SdkConfig
from .result import ResultCode

EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2


def _config(args) -> SdkConfig:
    config = SdkConfig.load(args.config)
    if args.namespace is not None:
        config.namespace = args.namespace
        config.__post_init__()
    return config


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def cmd_list(args) -> int:
    """Print the catalog."""
    config = _config(args)
    topics = [{'key': t.key, 'name': config.resolve(t.name),
               'type': t.msg_type, 'rate_hz': t.rate_hz,
               'description': t.description} for t in GNSS_TOPICS]
    services = [{'key': s.key, 'activate': config.resolve(s.activate),
                 'deactivate': config.resolve(s.deactivate),
                 'type': s.srv_type, 'description': s.description,
                 'physical_effect': s.physical_effect}
                for s in SERVICE_FUNCTIONS]
    if args.json:
        print(_json({'topics': topics, 'service_functions': services}))
        return EXIT_OK
    print(f'GNSS/INS topics ({len(topics)}):')
    for t in topics:
        print(f"  {t['name']:<45} {t['rate_hz']:>6g} Hz  {t['type']}")
    print(f'Service functions ({len(services)}, activate/deactivate pairs):')
    for s in services:
        flag = ' [physical]' if s['physical_effect'] else ''
        print(f"  {s['key']:<17} {s['activate']}{flag}")
        print(f"  {'':<17} {s['deactivate']}")
    return EXIT_OK


def cmd_check(args) -> int:
    """Discover endpoints on the ROS graph (read-only)."""
    from .session import OrisSession

    with OrisSession(_config(args), 'oris_sdk_check') as sdk:
        results = sdk.check_endpoints(args.wait)
    if args.json:
        print(_json([asdict(r) for r in results]))
    else:
        for r in results:
            print(f'{r.code.value:<12} {r.kind:<8} {r.name}'
                  + (f'  ({r.message})' if r.message else ''))
        ok = sum(r.code == ResultCode.OK for r in results)
        print(f'{ok}/{len(results)} endpoints OK')
    return EXIT_OK if all(r.code == ResultCode.OK for r in results) \
        else EXIT_FAIL


def cmd_gnss(args) -> int:
    """Monitor GNSS/INS topics for a while and print a summary."""
    from .session import OrisSession

    def on_sample(sample):
        if args.verbose:
            state = 'OK' if sample.valid else '; '.join(sample.issues)
            print(f'[{sample.topic_key}] {state} {_json(sample.data)}')

    with OrisSession(_config(args), 'oris_sdk_gnss') as sdk:
        monitor = sdk.gnss(args.topics or None, on_sample)
        sdk.spin_for(args.duration)
        report = []
        for st in monitor.status():
            latest = monitor.latest(st.key)
            rate = st.observed_rate_hz
            report.append({
                'key': st.key, 'name': st.name, 'code': st.code.value,
                'nominal_rate_hz': st.nominal_rate_hz,
                'observed_rate_hz': round(rate, 2) if rate else None,
                'count': st.count, 'invalid': st.invalid_count,
                'reason': st.reason,
                'latest': latest.data if latest else None})
    if args.json:
        print(_json(report))
    else:
        for r in report:
            rate = r['observed_rate_hz']
            print(f"{r['code']:<16} {r['name']:<45} n={r['count']:<5} "
                  f"rate={rate if rate is not None else '-'}/"
                  f"{r['nominal_rate_hz']:g} Hz  {r['reason']}")
    return EXIT_OK if all(r['code'] == 'OK' for r in report) else EXIT_FAIL


def cmd_call(args) -> int:
    """Call a service function (dry-run unless --execute)."""
    from .session import OrisSession

    spec = SERVICES_BY_KEY[args.function]
    approved = args.operator_approved
    if args.execute and args.action == 'activate' and spec.physical_effect:
        print(f'WARNING: {spec.key}: {spec.effect_note}', file=sys.stderr)
        if approved and sys.stdin.isatty() and not args.yes:
            answer = input(f'Type the function name ({spec.key}) to '
                           'confirm operator approval: ')
            approved = answer.strip() == spec.key
    with OrisSession(_config(args), 'oris_sdk_call') as sdk:
        result = sdk.services.call(args.function, args.action,
                                   execute=args.execute,
                                   operator_approved=approved)
    print(_json(asdict(result)))
    return EXIT_OK if result.code in (ResultCode.OK, ResultCode.DRY_RUN) \
        else EXIT_FAIL


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog='oris_sdk', description='ORIS payload ROS2 interface SDK tool')
    parser.add_argument('--config', help='YAML config file '
                        '(default: $ORIS_SDK_CONFIG or built-in defaults)')
    parser.add_argument('--namespace', help='robot namespace override')
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('list', help='print endpoint catalog')
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_list)

    p = sub.add_parser('check', help='read-only endpoint discovery')
    p.add_argument('--wait', type=float, default=2.0,
                   help='discovery wait in seconds')
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_check)

    p = sub.add_parser('gnss', help='read-only GNSS/INS monitor')
    p.add_argument('--duration', type=float, default=5.0)
    p.add_argument('--topics', nargs='*',
                   choices=[t.key for t in GNSS_TOPICS])
    p.add_argument('--json', action='store_true')
    p.add_argument('-v', '--verbose', action='store_true')
    p.set_defaults(func=cmd_gnss)

    p = sub.add_parser('call', help='call a service function '
                       '(dry-run unless --execute)')
    p.add_argument('function', choices=sorted(SERVICES_BY_KEY))
    p.add_argument('action', choices=('activate', 'deactivate'))
    p.add_argument('--execute', action='store_true',
                   help='actually call the service')
    p.add_argument('--operator-approved', action='store_true',
                   help='operator approves a call that may cause motion')
    p.add_argument('--yes', action='store_true',
                   help='skip the interactive confirmation prompt')
    p.set_defaults(func=cmd_call)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--ros-args' in argv:  # ROS arguments are handled by rclpy.init
        argv = argv[:argv.index('--ros-args')]
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, OSError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        return EXIT_FAIL


if __name__ == '__main__':
    sys.exit(main())
