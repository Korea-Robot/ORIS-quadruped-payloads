# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""Read-only discovery of the 15 public endpoints on the ROS2 graph."""

from dataclasses import dataclass
import time
from typing import List, Optional

from rclpy.node import Node

from .catalog import GNSS_TOPICS, SERVICE_FUNCTIONS
from .config import SdkConfig
from .gnss import load_message_type
from .result import ResultCode


@dataclass
class EndpointCheck:
    """Discovery result of one endpoint."""

    kind: str           # 'topic' | 'service'
    key: str
    name: str
    expected_type: str
    code: ResultCode
    advertised_types: List[str]
    local_type_available: bool
    message: str = ''


def _graph(node: Node):
    topics = dict(node.get_topic_names_and_types())
    services = dict(node.get_service_names_and_types())
    return topics, services


def check_endpoints(node: Node, config: Optional[SdkConfig] = None,
                    discovery_wait_s: float = 2.0,
                    spin=None) -> List[EndpointCheck]:
    """
    Check presence and type of every public endpoint.

    ``spin`` is an optional callable ``spin(seconds)`` used to process
    discovery traffic while waiting. Nothing is called or published.
    """
    config = config or SdkConfig()
    deadline = time.monotonic() + max(0.0, discovery_wait_s)
    while time.monotonic() < deadline:
        if spin is not None:
            spin(0.1)
        else:
            time.sleep(0.1)
    topics, services = _graph(node)
    results: List[EndpointCheck] = []

    def classify(kind, key, name, expected, graph, local_ok, local_msg):
        advertised = list(graph.get(name, []))
        if not advertised:
            code, msg = ResultCode.UNAVAILABLE, 'not found on the ROS graph'
        elif expected not in advertised:
            code = ResultCode.UNSUPPORTED
            msg = f'type mismatch: advertised {advertised}'
        elif not local_ok:
            code, msg = ResultCode.UNSUPPORTED, local_msg
        else:
            code, msg = ResultCode.OK, ''
        results.append(EndpointCheck(kind, key, name, expected, code,
                                     advertised, local_ok, msg))

    for spec in GNSS_TOPICS:
        try:
            load_message_type(spec.msg_type)
            local_ok, local_msg = True, ''
        except ImportError as exc:
            local_ok, local_msg = False, str(exc)
        classify('topic', spec.key, config.resolve(spec.name),
                 spec.msg_type, topics, local_ok, local_msg)
    for fn in SERVICE_FUNCTIONS:
        for action in ('activate', 'deactivate'):
            classify('service', f'{fn.key}.{action}',
                     config.resolve(fn.endpoint(action)), fn.srv_type,
                     services, True, '')
    return results
