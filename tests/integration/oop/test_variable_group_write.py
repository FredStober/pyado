"""Integration tests for VariableGroup OOP class (write), on a throwaway group."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import uuid

from pyado.exceptions import AzureDevOpsError
from pyado.oop import Project
from pyado.raw import VariableInfo


def test_write_variable_group(proj: Project) -> None:
    """Exercise VariableGroup.set_variable() and unset_variable()."""
    vg = proj.pipelines.create_variable_group(
        f"pyado-it-{uuid.uuid4().hex[:6]}", {"_test": VariableInfo(value="smoke")}
    )
    try:
        vg.set_variable("added", "pyado-it-value")
        vg.refresh()
        assert "added" in vg.variables
        vg.unset_variable("added")
        vg.refresh()
        assert "added" not in vg.variables
    finally:
        with contextlib.suppress(AzureDevOpsError):
            vg.delete()
