# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""SDK configuration (namespace, timeouts, QoS) loaded from YAML or env."""

from dataclasses import asdict, dataclass, fields
import math
import os
from typing import Any, Mapping, Optional

from .catalog import resolve_name

#: Environment variable pointing to a YAML configuration file.
CONFIG_ENV = 'ORIS_SDK_CONFIG'
#: Environment variable overriding the robot namespace.
NAMESPACE_ENV = 'ORIS_SDK_NAMESPACE'


@dataclass
class SdkConfig:
    """Runtime configuration of the SDK."""

    #: Robot namespace prefixed to every endpoint ('' = no prefix).
    namespace: str = ''
    #: Seconds to wait for a service server to appear.
    wait_for_service_timeout_s: float = 2.0
    #: Seconds to wait for a service response.
    service_timeout_s: float = 5.0
    #: A topic sample older than this (receive time - header stamp) is STALE.
    stale_after_s: float = 2.0
    #: Subscriber reliability: 'best_effort' (matches any publisher) or
    #: 'reliable'.
    reliability: str = 'best_effort'
    #: Subscriber history depth.
    qos_depth: int = 10

    def __post_init__(self) -> None:
        """Validate values."""
        resolve_name(self.namespace, '/x')  # raises on invalid namespace
        for name in ('wait_for_service_timeout_s', 'service_timeout_s',
                     'stale_after_s'):
            value = getattr(self, name)
            if isinstance(value, bool) or \
                    not isinstance(value, (int, float)) or \
                    not math.isfinite(value) or value <= 0:
                raise ValueError(f'{name} must be a positive finite number')
            setattr(self, name, float(value))
        if self.reliability not in ('best_effort', 'reliable'):
            raise ValueError("reliability must be 'best_effort' or "
                             "'reliable'")
        if isinstance(self.qos_depth, bool) or \
                not isinstance(self.qos_depth, int) or self.qos_depth < 1:
            raise ValueError('qos_depth must be a positive integer')

    def resolve(self, name: str) -> str:
        """Resolve an absolute endpoint name with the configured namespace."""
        return resolve_name(self.namespace, name)

    def to_dict(self) -> dict:
        """Return the configuration as a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_mapping(cls, data: Optional[Mapping[str, Any]]) -> 'SdkConfig':
        """Build a config from a mapping, rejecting unknown keys."""
        data = dict(data or {})
        # Allow a top level 'oris_sdk:' section.
        if set(data) == {'oris_sdk'}:
            data = dict(data['oris_sdk'] or {})
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(f'unknown configuration keys: {unknown}')
        return cls(**data)

    @classmethod
    def from_yaml(cls, path: str) -> 'SdkConfig':
        """Load a configuration from a YAML file."""
        import yaml  # python3-yaml, a standard ROS2 dependency

        with open(path, 'r', encoding='utf-8') as stream:
            try:
                data = yaml.safe_load(stream)
            except yaml.YAMLError as exc:
                raise ValueError(f'invalid YAML in {path}: {exc}') from exc
        if data is not None and not isinstance(data, dict):
            raise ValueError(f'{path}: top level must be a mapping')
        return cls.from_mapping(data)

    @classmethod
    def load(cls, path: Optional[str] = None,
             environ: Optional[Mapping[str, str]] = None) -> 'SdkConfig':
        """
        Load from ``path``, else ``$ORIS_SDK_CONFIG``, else defaults.

        ``$ORIS_SDK_NAMESPACE`` overrides the namespace when set.
        """
        env = os.environ if environ is None else environ
        path = path or env.get(CONFIG_ENV)
        config = cls.from_yaml(path) if path else cls()
        if env.get(NAMESPACE_ENV) is not None:
            config.namespace = env[NAMESPACE_ENV]
            config.__post_init__()
        return config
