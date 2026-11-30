# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""Convenience session that owns an rclpy node and executor."""

import time
from typing import Iterable, List, Optional

import rclpy
from rclpy.executors import SingleThreadedExecutor

from .config import SdkConfig
from .discovery import check_endpoints, EndpointCheck
from .gnss import GnssMonitor, SampleCallback
from .services import MissionServices


class OrisSession:
    """
    Context manager bundling node, executor, GNSS monitor and services.

    Example::

        with OrisSession() as sdk:
            gnss = sdk.gnss()
            sdk.spin_for(3.0)
            print(gnss.latest('ekf_llh_position'))
            print(sdk.services.activate('bag_recorder'))  # dry-run
    """

    def __init__(self, config: Optional[SdkConfig] = None,
                 node_name: str = 'oris_sdk_client', args=None):
        self.config = config or SdkConfig()
        self._owns_context = not rclpy.ok()
        if self._owns_context:
            rclpy.init(args=args)
        self.node = rclpy.create_node(node_name)
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.node)
        self.services = MissionServices(self.node, self.config,
                                        self.executor)
        self._monitors: List[GnssMonitor] = []

    def gnss(self, keys: Optional[Iterable[str]] = None,
             callback: Optional[SampleCallback] = None) -> GnssMonitor:
        """Create a read-only GNSS/INS monitor."""
        monitor = GnssMonitor(self.node, self.config, keys, callback)
        self._monitors.append(monitor)
        return monitor

    def spin_for(self, seconds: float) -> None:
        """Process callbacks for ``seconds``."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.executor.spin_once(
                timeout_sec=min(0.05, max(0.0, deadline - time.monotonic())))

    def check_endpoints(self,
                        discovery_wait_s: float = 2.0) -> List[EndpointCheck]:
        """Read-only check of the 15 public endpoints."""
        return check_endpoints(self.node, self.config, discovery_wait_s,
                               spin=self.spin_for)

    def close(self) -> None:
        """Release ROS resources."""
        for monitor in self._monitors:
            monitor.destroy()
        self.services.destroy()
        self.executor.remove_node(self.node)
        self.node.destroy_node()
        self.executor.shutdown()
        if self._owns_context and rclpy.ok():
            rclpy.shutdown()

    def __enter__(self) -> 'OrisSession':
        """Enter the context."""
        return self

    def __exit__(self, *exc) -> None:
        """Close the session."""
        self.close()
