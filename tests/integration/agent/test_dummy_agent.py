"""Integration test: a dummy self-hosted agent that runs one pipeline job.

The test registers a throw-away agent in the project's self-hosted pool,
creates a scratch pipeline whose only job *demands that agent by name*, runs
it, lets the dummy agent execute the job's single ``script`` step, and removes
everything again.

Safety:

* the pipeline demands ``Agent.Name -equals <unique name>``, so no other agent
  can take its job, and the dummy agent can only ever see its own build;
* the agent refuses to run a script other than the one this test committed,
  so it never executes text that came from anywhere else;
* the pool must be self-hosted and have **no other agent** in it, otherwise the
  test is skipped (a Microsoft-hosted pool cannot take a registration).

Cleanup order (innermost first): cancel and delete the pipeline and its
branch, close the session, unregister the agent.  A leftover is reported.

The agent protocol is not publicly documented (see
:mod:`pyado_agent.protocol`), so this is also the first live
verification of it: expect to adjust the protocol code if a step fails.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import threading
import time
import uuid
from collections.abc import Generator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import pyado_agent
from pyado import raw
from pyado.oop import (
    AgentPool,
    AgentQueue,
    Build,
    Project,
    Repository,
)
from pyado.raw import (
    BuildResult,
    BuildStatus,
    PipelineResourceType,
)
from pyado_agent import (
    AgentJob,
    AgentMessageEnvelope,
    AgentSession,
    JobRequestResult,
    generate_agent_keypair,
)
from tests.integration.oop._scratch import scratch_pipeline
from tests.integration.raw._support import console

_SCRIPT = "echo pyado-dummy-agent-ok"
_SCRIPT_ARGV = ["echo", "pyado-dummy-agent-ok"]
_STEP_NAME = "dummy agent step"
_OUTPUT_MARKER = "pyado-dummy-agent-ok"
_START_TIMEOUT_SECONDS = 180
_FINISH_TIMEOUT_SECONDS = 240
_JOIN_TIMEOUT_SECONDS = 90


@dataclass
class _AgentOutcome:
    """What the dummy agent thread saw (read by the test thread)."""

    jobs_seen: int = 0
    script_output: str = ""
    errors: list[BaseException] = field(default_factory=list)


def _find_pool_and_queue(proj: Project) -> tuple[AgentPool, AgentQueue]:
    """Return an empty self-hosted pool and the project queue backed by it.

    Returns:
        The pool and its queue.
    """
    for queue in proj.pipelines.iter_agent_queues():
        if queue.pool_id is None:
            continue
        pool = next(
            (p for p in proj.org.iter_agent_pools() if p.id == queue.pool_id), None
        )
        if pool is None or pool.is_hosted:
            continue
        if pool.list_agents():
            pytest.skip(reason=f"pool {pool.name!r} already has agents")
        return pool, queue
    pytest.skip(reason="project has no queue on a self-hosted pool")


@contextlib.contextmanager
def _registered_agent(
    pool: AgentPool,
) -> Generator[tuple[pyado_agent.AgentRegistration, rsa.RSAPrivateKey]]:
    """Register a uniquely named agent and unregister it on exit.

    Yields:
        The registration and the private key.
    """
    key = generate_agent_keypair()
    name = f"pyado-it-agent-{uuid.uuid4().hex[:8]}"
    registration = pyado_agent.register_agent(
        pool, name, key, version="4.268.0", os_description="pyado integration test"
    )
    console.print(f"  registered agent {registration.name} (id {registration.id})")
    try:
        yield registration, key
    finally:
        try:
            pyado_agent.delete_agent(pool, registration.id)
        except Exception as ex:
            console.print(f"  LEFTOVER: agent {registration.id} not deleted: {ex}")


def _run_job(
    job: AgentJob, outcome: _AgentOutcome, org_name: str, project_id: str
) -> None:
    """Execute the single script step of *job* and report it.

    The script must equal ``_SCRIPT``: this agent never runs anything else.

    Raises:
        RuntimeError: If the steps are not exactly the committed script, or the
            job message carries no token / plan to report completion with.
    """
    message = job.message
    scripts = [
        step.get("inputs", {}).get("script")
        for step in message.steps
        if step.get("reference", {}).get("name") in {"CmdLine", "script"}
    ]
    if scripts != [_SCRIPT]:
        console.print(f"  steps received: {message.steps!r}")
        msg = f"unexpected steps in job, refusing to run: {scripts!r}"
        raise RuntimeError(msg)
    token = message.system_access_token()
    plan_id = (message.plan or {}).get("planId")
    if token is None or plan_id is None:
        msg = "job message has no SystemVssConnection token or plan id"
        raise RuntimeError(msg)

    outcome.jobs_seen += 1
    # The argv is the constant the test committed; nothing from the job is run.
    completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
        _SCRIPT_ARGV, capture_output=True, text=True, timeout=60, check=False
    )
    outcome.script_output = completed.stdout
    console.print(
        f"  job output: {completed.stdout.strip()!r} (rc {completed.returncode})"
    )
    result = (
        JobRequestResult.SUCCEEDED
        if completed.returncode == 0
        else JobRequestResult.FAILED
    )

    # A PAT cannot raise plan events; the job's own token can.
    project_call = raw.ApiCall(
        session=raw.get_session(bearer_token=token),
        url=f"https://dev.azure.com/{org_name}/{project_id}/_apis",
    )
    plan_call = raw.get_plan_api_call(project_call, "build", plan_id)
    pyado_agent.post_job_completed(
        plan_call, job_id=message.job_id, request_id=message.request_id, result=result
    )
    job.finish(result)


def _handle_next_message(
    session: AgentSession,
    outcome: _AgentOutcome,
    org_name: str,
    project_id: str,
) -> bool:
    """Poll once and run the job if the message is one.

    Returns:
        True once a job was handled, False to keep polling.
    """
    envelope: AgentMessageEnvelope | None = session.poll()
    if envelope is None:
        return False
    console.print(f"  agent got message {envelope.message_type}")
    if envelope.message_type != pyado_agent.JOB_REQUEST_MESSAGE_TYPE:
        return False
    job = AgentJob(session, pyado_agent.parse_job_request(envelope.body))
    _run_job(job, outcome, org_name, project_id)
    return True


def _fail_own_open_requests(session: AgentSession, agent_id: int) -> None:
    """Fail every unfinished job request reserved for *agent_id*.

    ADO refuses to delete an agent that "is running a job", and a job the agent
    could not understand stays assigned until its 10-minute lock expires.
    Failing the request releases it at once.  Only requests reserved for this
    test's own agent are touched.
    """
    call = session._authenticated_call()
    listing = call.get("jobrequests", version="7.1")
    for item in listing.get("value", []):
        reserved = item.get("reservedAgent") or {}
        if item.get("finishTime") or reserved.get("id") != agent_id:
            continue
        pyado_agent.patch_job_request(
            call,
            request_id=item["requestId"],
            lock_token=UUID(int=0),
            agent_id=agent_id,
            finish_time=datetime.now(UTC),
            result=JobRequestResult.FAILED,
        )
        console.print(f"  released request {item['requestId']}")


def _agent_loop(
    session: AgentSession,
    outcome: _AgentOutcome,
    stop: threading.Event,
    org_name: str,
    project_id: str,
    agent_id: int,
) -> None:
    """Poll until one job was handled or *stop* is set (runs in a thread).

    A job that cannot be parsed or run is reported as failed, so that it does
    not stay assigned to the agent.
    """
    try:
        while not stop.is_set():
            if _handle_next_message(session, outcome, org_name, project_id):
                return
    except BaseException as ex:
        outcome.errors.append(ex)
        with contextlib.suppress(Exception):
            _fail_own_open_requests(session, agent_id)


def _wait_for_completion(build: Build) -> None:
    """Wait until the build is completed."""
    deadline = time.monotonic() + _FINISH_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        build.refresh()
        if build.status == BuildStatus.COMPLETED:
            return
        time.sleep(5)


def test_dummy_agent_runs_a_pipeline_job(
    proj: Project, repo: Repository | None, org_url: str
) -> None:
    """Register an agent, run a scratch pipeline on it and clean up."""
    console.print("\n=== Dummy agent ===")
    if repo is None:
        pytest.skip(reason="project has no repository")
    pool, queue = _find_pool_and_queue(proj)
    org_name = org_url.rsplit("/", 1)[-1]

    with _registered_agent(pool) as (registration, key):
        demand = f"Agent.Name -equals {registration.name}"
        yaml = (
            "trigger: none\n"
            "pool:\n"
            f"  name: {pool.name}\n"
            "  demands:\n"
            f"    - {demand}\n"
            "steps:\n"
            f"  - script: {_SCRIPT}\n"
            f"    displayName: {_STEP_NAME}\n"
        )
        outcome = _AgentOutcome()
        stop = threading.Event()
        session = AgentSession.open(pool, registration, key)
        worker = threading.Thread(
            target=_agent_loop,
            args=(session, outcome, stop, org_name, str(proj.id), registration.id),
            daemon=True,
        )
        try:
            with scratch_pipeline(proj, repo, yaml=yaml, queue=queue) as pipeline:
                # A pipeline may only use a queue it is authorised for; without
                # this the build waits forever on a Checkpoint.Authorization.
                # The grant belongs to the scratch pipeline and goes with it.
                pipeline.authorize_resource(PipelineResourceType.QUEUE, str(queue.id))
                worker.start()
                build = proj.pipelines.start_build(pipeline.id)
                console.print(f"  started build {build.id}")
                _wait_for_completion(build)
        finally:
            stop.set()
            session.close()
            worker.join(timeout=_JOIN_TIMEOUT_SECONDS)

        assert not outcome.errors, outcome.errors
        assert outcome.jobs_seen == 1
        assert _OUTPUT_MARKER in outcome.script_output
        assert build.status == BuildStatus.COMPLETED
        assert build.result == BuildResult.SUCCEEDED
        assert [a.name for a in pool.list_agents()] == [registration.name]
