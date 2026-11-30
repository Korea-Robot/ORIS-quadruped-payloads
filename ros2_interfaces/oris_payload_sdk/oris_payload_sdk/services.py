# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""
Call wrappers for the 6 mission/autonomy service functions.

Safety policy (enforced client side, before any request is sent):

* Every call is a **dry-run** unless ``execute=True``. A dry-run only checks
  that the service exists with the expected type; it never calls it.
* Activating a function with ``physical_effect=True`` (autonomous driving,
  mapping, gimbal) additionally requires ``operator_approved=True``.
* A successful call means the server *accepted* the request.
  ``std_srvs/srv/Empty`` carries no completion information, so the physical
  result is always reported as ``NOT_REPORTED`` and must be checked through
  other means.
"""

import time
from typing import Dict, List, Optional

import rclpy
from rclpy.executors import Executor
from rclpy.node import Node
from std_srvs.srv import Empty

from .catalog import get_service_function, ServiceFunctionSpec
from .config import SdkConfig
from .result import PhysicalCompletion, ResultCode, ServiceCallResult

EXPECTED_SRV_TYPE = 'std_srvs/srv/Empty'


class MissionServices:
    """Client side wrapper for the activate/deactivate service pairs."""

    def __init__(self, node: Node, config: Optional[SdkConfig] = None,
                 executor: Optional[Executor] = None):
        self._node = node
        self._config = config or SdkConfig()
        self._executor = executor
        self._clients: Dict[str, object] = {}

    def _client(self, endpoint: str):
        if endpoint not in self._clients:
            self._clients[endpoint] = self._node.create_client(
                Empty, endpoint)
        return self._clients[endpoint]

    def _advertised_types(self, endpoint: str) -> List[str]:
        for name, types in self._node.get_service_names_and_types():
            if name == endpoint:
                return list(types)
        return []

    def activate(self, key: str, *, execute: bool = False,
                 operator_approved: bool = False) -> ServiceCallResult:
        """Activate function ``key`` (dry-run unless ``execute``)."""
        return self.call(key, 'activate', execute=execute,
                         operator_approved=operator_approved)

    def deactivate(self, key: str, *,
                   execute: bool = False) -> ServiceCallResult:
        """Deactivate function ``key`` (dry-run unless ``execute``)."""
        return self.call(key, 'deactivate', execute=execute)

    def call(self, key: str, action: str, *, execute: bool = False,
             operator_approved: bool = False) -> ServiceCallResult:
        """Call ``action`` ('activate'|'deactivate') of function ``key``."""
        started = time.monotonic()
        try:
            spec = get_service_function(key)
            endpoint = self._config.resolve(spec.endpoint(action))
        except (KeyError, ValueError) as exc:
            return ServiceCallResult(key, action, '',
                                     ResultCode.INVALID_ARGUMENT,
                                     message=str(exc))

        def result(code: ResultCode, message: str,
                   accepted: bool = False) -> ServiceCallResult:
            # Once a request has been sent, its physical effect is unknown
            # to the client (even on timeout or error).
            sent = code in (ResultCode.OK, ResultCode.TIMEOUT,
                            ResultCode.INTERNAL_ERROR)
            return ServiceCallResult(
                key, action, endpoint, code, accepted,
                (PhysicalCompletion.NOT_REPORTED if sent
                 else PhysicalCompletion.NOT_REQUESTED),
                message, time.monotonic() - started)

        # Only a literal True enables execution / approval.
        execute = execute is True
        operator_approved = operator_approved is True
        if execute and self._needs_approval(spec, action) and \
                not operator_approved:
            return result(ResultCode.REJECTED_BY_POLICY,
                          f'{key} may cause physical motion '
                          f'({spec.effect_note}); operator approval is '
                          'required (operator_approved=True).')

        client = self._client(endpoint)
        if not client.wait_for_service(
                timeout_sec=self._config.wait_for_service_timeout_s):
            return result(ResultCode.UNAVAILABLE,
                          f'service {endpoint} not available within '
                          f'{self._config.wait_for_service_timeout_s:.1f} s')
        types = self._advertised_types(endpoint)
        if types and EXPECTED_SRV_TYPE not in types:
            return result(ResultCode.UNSUPPORTED,
                          f'service {endpoint} has type {types}, expected '
                          f'{EXPECTED_SRV_TYPE}')
        if not execute:
            return result(ResultCode.DRY_RUN,
                          f'service {endpoint} is available; not called '
                          '(dry-run). Pass execute=True to call it.')

        future = client.call_async(Empty.Request())
        rclpy.spin_until_future_complete(
            self._node, future, executor=self._executor,
            timeout_sec=self._config.service_timeout_s)
        if not future.done():
            future.cancel()
            return result(ResultCode.TIMEOUT,
                          f'no response from {endpoint} within '
                          f'{self._config.service_timeout_s:.1f} s. The '
                          'request may still be processed by the server.')
        exc = future.exception()
        if exc is not None:
            return result(ResultCode.INTERNAL_ERROR,
                          f'service call failed: {exc!r}')
        return result(ResultCode.OK,
                      'request accepted by the server; physical completion '
                      'is not reported by std_srvs/Empty.', accepted=True)

    @staticmethod
    def _needs_approval(spec: ServiceFunctionSpec, action: str) -> bool:
        return action == 'activate' and spec.physical_effect

    def destroy(self) -> None:
        """Destroy all service clients."""
        for client in self._clients.values():
            self._node.destroy_client(client)
        self._clients.clear()
