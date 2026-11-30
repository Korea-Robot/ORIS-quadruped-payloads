# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
"""Result and error codes shared by the SDK."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ResultCode(str, Enum):
    """
    Result codes.

    The first group follows the common interface specification. The second
    group is SDK specific (client side conditions).
    """

    # Common interface specification codes
    OK = 'OK'
    UNSUPPORTED = 'UNSUPPORTED'
    INVALID_ARGUMENT = 'INVALID_ARGUMENT'
    STALE = 'STALE'
    NOT_READY = 'NOT_READY'
    INTERNAL_ERROR = 'INTERNAL_ERROR'
    # SDK (client side) codes
    DRY_RUN = 'DRY_RUN'
    UNAVAILABLE = 'UNAVAILABLE'
    TIMEOUT = 'TIMEOUT'
    REJECTED_BY_POLICY = 'REJECTED_BY_POLICY'


class PhysicalCompletion(str, Enum):
    """
    Physical completion state of a requested function.

    ``std_srvs/srv/Empty`` responses only tell that the server *accepted*
    (handled) the request. Whether the robot or payload actually reached the
    requested physical state is NOT reported by these services and must be
    confirmed separately (e.g. via state topics or operator observation).
    """

    #: A request was sent (accepted, timed out or failed); the physical
    #: outcome is not reported to the client.
    NOT_REPORTED = 'NOT_REPORTED'
    #: No request was sent (dry-run, policy rejection, unavailable).
    NOT_REQUESTED = 'NOT_REQUESTED'


@dataclass
class ServiceCallResult:
    """Outcome of one service function call."""

    function: str
    action: str
    endpoint: str
    code: ResultCode
    accepted: bool = False
    physical_completion: PhysicalCompletion = PhysicalCompletion.NOT_REQUESTED
    message: str = ''
    elapsed_s: float = 0.0
    extra: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """Return True when the request was accepted by the server."""
        return self.code == ResultCode.OK and self.accepted


class SdkError(RuntimeError):
    """Base SDK error carrying a :class:`ResultCode`."""

    def __init__(self, code: ResultCode, message: str,
                 detail: Optional[str] = None):
        super().__init__(f'{code.value}: {message}')
        self.code = code
        self.detail = detail
