"""Integration tests for sprint iteration and approval endpoints."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import random
from functools import partial

from pyado import raw
from tests.integration.raw._support import _read_or_skip, _take, console


def _take_iterations(
    project_api_call: raw.ApiCall, timeframe: raw.SprintIterationTimeframe | None
) -> list[raw.SprintIterationInfo]:
    return _take(raw.iter_sprint_iterations(project_api_call, timeframe), 5)


def _take_approvals(
    project_api_call: raw.ApiCall, state: raw.PipelineApprovalStatus | None
) -> list[raw.PipelineApproval]:
    return _take(raw.iter_approvals(project_api_call, state), 5)


def test_sprint_iterations_read(
    project_api_call: raw.ApiCall,
    rng: random.Random,
) -> None:
    """Iterate sprint iterations with various timeframe filters."""
    console.print("\n=== SPRINT ITERATIONS (read) ===")

    timeframe_options: list[raw.SprintIterationTimeframe | None] = [
        None,
        raw.SprintIterationTimeframe.CURRENT,
    ]
    rng.shuffle(timeframe_options)

    for tf in timeframe_options[:3]:
        found = _read_or_skip(partial(_take_iterations, project_api_call, tf))
        assert len(found) <= 5


def test_approvals_read(
    project_api_call: raw.ApiCall,
    rng: random.Random,
) -> None:
    """List approvals with various status filters."""
    console.print("\n=== APPROVALS (read) ===")

    state_variants: list[raw.PipelineApprovalStatus | None] = [
        None,
        raw.PipelineApprovalStatus.PENDING,
        raw.PipelineApprovalStatus.APPROVED,
        raw.PipelineApprovalStatus.REJECTED,
        raw.PipelineApprovalStatus.CANCELED,
    ]
    rng.shuffle(state_variants)

    for state in state_variants[:3]:
        approvals = _read_or_skip(
            partial(_take_approvals, project_api_call, state),
        )
        assert len(approvals) <= 5
    assert isinstance(_read_or_skip(lambda: raw.list_approvals(project_api_call)), list)
