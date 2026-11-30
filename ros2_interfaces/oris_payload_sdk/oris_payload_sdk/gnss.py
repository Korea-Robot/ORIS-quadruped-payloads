# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""Read-only subscriber for the 9 GNSS/INS topics."""

from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional

from rclpy.node import Node
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy
from rosidl_runtime_py.utilities import get_message

from .catalog import get_topic, GNSS_TOPICS, TopicSpec
from .config import SdkConfig
from .result import ResultCode
from .validation import build_sample, Sample

SampleCallback = Callable[[Sample], None]


@dataclass
class TopicStatus:
    """Reception statistics of one topic."""

    key: str
    name: str
    msg_type: str
    nominal_rate_hz: float
    code: ResultCode
    reason: str = ''
    count: int = 0
    invalid_count: int = 0
    first_received_s: Optional[float] = None
    last_received_s: Optional[float] = None

    @property
    def observed_rate_hz(self) -> Optional[float]:
        """Return the mean receive rate, or None with fewer than 2 samples."""
        if (self.count < 2 or self.first_received_s is None
                or self.last_received_s is None):
            return None
        span = self.last_received_s - self.first_received_s
        return (self.count - 1) / span if span > 0 else None


def load_message_type(msg_type: str):
    """Import a ROS2 message class; raise ImportError with guidance."""
    try:
        return get_message(msg_type)
    except (ModuleNotFoundError, AttributeError, ValueError) as exc:
        package = msg_type.split('/', 1)[0]
        raise ImportError(
            f'message type {msg_type} is not available ({exc}). '
            f'Install the ROS2 package {package!r} '
            f'(e.g. apt install ros-$ROS_DISTRO-'
            f'{package.replace("_", "-")}).') from exc


class GnssMonitor:
    """
    Subscribe to GNSS/INS topics and keep validated latest samples.

    The monitor never publishes anything (read-only). Topics whose message
    package is not installed are reported as ``UNSUPPORTED``; no substitute
    type is used.
    """

    def __init__(self, node: Node, config: Optional[SdkConfig] = None,
                 keys: Optional[Iterable[str]] = None,
                 callback: Optional[SampleCallback] = None):
        self._node = node
        self._config = config or SdkConfig()
        self._callback = callback
        self._latest: Dict[str, Sample] = {}
        self._status: Dict[str, TopicStatus] = {}
        self._subscriptions = []
        specs = ([get_topic(k) for k in keys] if keys is not None
                 else list(GNSS_TOPICS))
        reliability = (ReliabilityPolicy.RELIABLE
                       if self._config.reliability == 'reliable'
                       else ReliabilityPolicy.BEST_EFFORT)
        qos = QoSProfile(history=HistoryPolicy.KEEP_LAST,
                         depth=self._config.qos_depth,
                         reliability=reliability)
        for spec in specs:
            self._add(spec, qos)

    def _add(self, spec: TopicSpec, qos: QoSProfile) -> None:
        name = self._config.resolve(spec.name)
        status = TopicStatus(spec.key, name, spec.msg_type, spec.rate_hz,
                             ResultCode.NOT_READY, 'no sample received yet')
        self._status[spec.key] = status
        try:
            msg_cls = load_message_type(spec.msg_type)
        except ImportError as exc:
            status.code = ResultCode.UNSUPPORTED
            status.reason = str(exc)
            self._node.get_logger().warning(
                f'{name}: {status.reason}')
            return
        self._subscriptions.append(self._node.create_subscription(
            msg_cls, name,
            lambda msg, s=spec: self._on_message(s, msg), qos))

    def _now_s(self) -> float:
        return self._node.get_clock().now().nanoseconds * 1e-9

    def _on_message(self, spec: TopicSpec, msg) -> None:
        now = self._now_s()
        sample = build_sample(spec.key, spec.msg_type, msg, now,
                              self._config.stale_after_s)
        status = self._status[spec.key]
        status.count += 1
        if status.first_received_s is None:
            status.first_received_s = now
        status.last_received_s = now
        if sample.valid:
            status.code, status.reason = ResultCode.OK, ''
        else:
            status.invalid_count += 1
            if any(i.startswith('STALE') for i in sample.issues):
                status.code = ResultCode.STALE
            elif any(i.startswith('NO_FIX') for i in sample.issues):
                status.code = ResultCode.NOT_READY
            else:
                status.code = ResultCode.INVALID_ARGUMENT
            status.reason = '; '.join(sample.issues)
        self._latest[spec.key] = sample
        if self._callback is not None:
            try:
                self._callback(sample)
            except Exception as exc:  # user callback must not kill us
                self._node.get_logger().error(
                    f'sample callback raised: {exc!r}')

    def latest(self, key: str) -> Optional[Sample]:
        """Return the latest sample of topic ``key`` (or None)."""
        get_topic(key)
        return self._latest.get(key)

    def status(self) -> List[TopicStatus]:
        """Return reception status of all monitored topics."""
        return list(self._status.values())

    def unsupported(self) -> List[TopicStatus]:
        """Return topics that cannot be subscribed in this environment."""
        return [s for s in self._status.values()
                if s.code == ResultCode.UNSUPPORTED]

    def destroy(self) -> None:
        """Destroy all subscriptions."""
        for sub in self._subscriptions:
            self._node.destroy_subscription(sub)
        self._subscriptions.clear()
