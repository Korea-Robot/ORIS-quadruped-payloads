# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
ORIS payload ROS2 interface SDK.

Lightweight client SDK for the public ROS2 interfaces of the ORIS quadruped
payload platform: 9 GNSS/INS topics, 6 mission/autonomy service functions
and the logical multi-platform common interface.

ROS-independent modules (catalog, config, result, validation,
common_interface) are imported eagerly. ROS-dependent classes are imported
lazily so the catalog can be used without a ROS2 installation.
"""

from .catalog import (GNSS_TOPICS, resolve_name, SERVICE_FUNCTIONS,
                      ServiceFunctionSpec, TopicSpec)
from .config import SdkConfig
from .result import (PhysicalCompletion, ResultCode, SdkError,
                     ServiceCallResult)
from .validation import FixStatus, Sample

__version__ = '0.1.0'

_LAZY = {
    'GnssMonitor': ('.gnss', 'GnssMonitor'),
    'MissionServices': ('.services', 'MissionServices'),
    'OrisSession': ('.session', 'OrisSession'),
    'check_endpoints': ('.discovery', 'check_endpoints'),
}

__all__ = [
    'FixStatus', 'GNSS_TOPICS', 'PhysicalCompletion', 'ResultCode',
    'Sample', 'SdkConfig', 'SdkError', 'SERVICE_FUNCTIONS',
    'ServiceCallResult', 'ServiceFunctionSpec', 'TopicSpec', 'resolve_name',
    '__version__', *_LAZY,
]


def __getattr__(name):
    """Lazily import ROS-dependent symbols."""
    if name in _LAZY:
        from importlib import import_module

        module, attr = _LAZY[name]
        return getattr(import_module(module, __name__), attr)
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
