"""Pipelines section of the Azure DevOps OOP layer.

Exposes :class:`ProjectPipelines` - the ``project.pipelines`` section object
- and :class:`PipelineLibrary` - the ``project.pipelines.library`` section
object - plus re-exports of all resource classes in this sub-package.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from pyado.oop.pipelines.agent import Agent, AgentPool, AgentQueue
from pyado.oop.pipelines.agent_session import (
    AgentJob,
    AgentMessageEnvelope,
    AgentSession,
)
from pyado.oop.pipelines.build import Build
from pyado.oop.pipelines.build_tests import CodeCoverage, TestResult, TestRun
from pyado.oop.pipelines.environment import Environment
from pyado.oop.pipelines.log_format import LogLines
from pyado.oop.pipelines.pipeline import Pipeline, PipelineRun
from pyado.oop.pipelines.pipeline_library import PipelineLibrary
from pyado.oop.pipelines.project_pipelines import ProjectPipelines
from pyado.oop.pipelines.secure_file import SecureFile
from pyado.oop.pipelines.task_group import TaskGroup
from pyado.oop.pipelines.timeline_session import (
    RecordOrder,
    StatusIcon,
    TimelineSession,
    TimelineTarget,
)
from pyado.oop.pipelines.variable_group import VariableGroup
from pyado.oop.settings.service_endpoint import ServiceEndpoint

__all__ = [
    "Agent",
    "AgentJob",
    "AgentMessageEnvelope",
    "AgentPool",
    "AgentQueue",
    "AgentSession",
    "Build",
    "CodeCoverage",
    "Environment",
    "LogLines",
    "Pipeline",
    "PipelineLibrary",
    "PipelineRun",
    "ProjectPipelines",
    "RecordOrder",
    "SecureFile",
    "ServiceEndpoint",
    "StatusIcon",
    "TaskGroup",
    "TestResult",
    "TestRun",
    "TimelineSession",
    "TimelineTarget",
    "VariableGroup",
]
