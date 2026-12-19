"""Integration tests for the self-hosted agent protocol (raw layer).

Registers a throw-away agent in an empty self-hosted pool, opens a message
session as that agent, long-polls once, closes the session and unregisters the
agent again.  No job is ever assigned to the agent: it has a unique name and
nothing demands it.  The full job round trip lives in
``tests/integration/oop/test_dummy_agent.py``.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import time
import uuid
from datetime import UTC, datetime

import pytest

import pyado_agent
import pyado_agent.protocol
from pyado import raw
from pyado.exceptions import AzureDevOpsConflictError, AzureDevOpsHttpError
from tests.integration.raw._support import console

_VERSION = "4.268.0"
_QUEUE_SETTLE_SECONDS = 2
_OPEN_ATTEMPTS = 30
_RETRY_SECONDS = 3
_ENVELOPE = {"requestId": 1, "jobId": str(uuid.UUID(int=1))}


def _find_empty_pool(org_api_call: raw.ApiCall) -> raw.ApiCall:
    """Return the call of an empty self-hosted pool, or skip the test."""
    for pool in raw.iter_agent_pools(org_api_call):
        if pool.is_hosted:
            continue
        pool_call = raw.get_agent_pool_api_call(org_api_call, pool.id)
        if not raw.list_agents(pool_call):
            return pool_call
    pytest.skip(reason="no empty self-hosted agent pool")


def _open_session(
    agent_call: raw.ApiCall, registration: pyado_agent.AgentRegistration
) -> pyado_agent.AgentSessionInfo:
    """Open a session, riding out the fresh agent's queue not existing yet.

    Returns:
        The open session.
    """
    time.sleep(_QUEUE_SETTLE_SECONDS)
    for _ in range(_OPEN_ATTEMPTS - 1):
        try:
            return pyado_agent.post_agent_session(
                agent_call,
                agent_id=registration.id,
                agent_name=registration.name,
                agent_version=_VERSION,
            )
        except (AzureDevOpsConflictError, AzureDevOpsHttpError):
            time.sleep(_RETRY_SECONDS)
    return pyado_agent.post_agent_session(
        agent_call,
        agent_id=registration.id,
        agent_name=registration.name,
        agent_version=_VERSION,
    )


def test_agent_protocol_crypto_helpers() -> None:
    """Round-trip the key helpers and parse a minimal job message."""
    key = pyado_agent.generate_agent_keypair()
    assert pyado_agent.private_key_from_pem(
        pyado_agent.private_key_to_pem(key)
    ).private_numbers() == (key.private_numbers())
    public = pyado_agent.make_agent_public_key(key)
    assert public.exponent
    assert public.modulus
    assertion = pyado_agent.make_client_assertion(
        key, uuid.uuid4(), "https://example.invalid/token", now=datetime.now(UTC)
    )
    assert assertion.count(".") == 2
    job = pyado_agent.parse_job_request(
        '{"requestId": 1, "jobId": "00000000-0000-0000-0000-000000000001"}'
    )
    assert job.request_id == _ENVELOPE["requestId"]
    with pytest.raises(ValueError, match="not a valid job message"):
        pyado_agent.parse_job_request("{}")


def test_agent_protocol_session(org_api_call: raw.ApiCall) -> None:
    """Register an agent, open and poll a session, then clean everything up."""
    console.print("\n=== AGENT PROTOCOL ===")
    pool_call = _find_empty_pool(org_api_call)
    key = pyado_agent.generate_agent_keypair()
    registration = pyado_agent.post_agent(
        pool_call,
        name=f"pyado-it-proto-{uuid.uuid4().hex[:8]}",
        version=_VERSION,
        os_description="pyado integration test",
        public_key=pyado_agent.make_agent_public_key(key),
    )
    try:
        authorization = registration.authorization
        assert authorization is not None
        assert authorization.client_id is not None
        assert authorization.authorization_url is not None
        token = pyado_agent.post_agent_access_token(
            authorization.authorization_url.unicode_string(),
            authorization.client_id,
            key,
        )
        agent_call = pool_call.model_copy(
            update={"session": raw.get_session(bearer_token=token.access_token)}
        )
        info = _open_session(agent_call, registration)
        try:
            wrapped = info.encryption_key
            if wrapped is not None and wrapped.encrypted:
                assert pyado_agent.decrypt_session_key(key, wrapped.value)
            message = pyado_agent.get_agent_message(agent_call, info.session_id)
            if message is not None:
                if message.iv and message.body and wrapped is not None:
                    aes_key = pyado_agent.decrypt_session_key(key, wrapped.value)
                    pyado_agent.decrypt_message_body(aes_key, message.iv, message.body)
                pyado_agent.delete_agent_message(
                    agent_call, info.session_id, message.message_id
                )
        finally:
            pyado_agent.delete_agent_session(agent_call, info.session_id)
    finally:
        pyado_agent.protocol.delete_agent(pool_call, registration.id)
