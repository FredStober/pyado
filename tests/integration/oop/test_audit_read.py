"""Integration tests: read-only OOP calls for the audit log."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from pyado.oop import Organization
from tests.integration.raw._support import _read_or_skip


def test_oop_audit_read(org: Organization) -> None:
    """Read audit streams and a short audit log window."""
    _read_or_skip(org.list_audit_streams)
    _read_or_skip(lambda: next(iter(org.iter_audit_log(batch_size=5)), None))
