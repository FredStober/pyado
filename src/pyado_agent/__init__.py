"""Self-hosted Azure DevOps agent support for pyado.

Install with the ``agent`` extra (``pip install pyado[agent]``): it needs the
``cryptography`` package for the agent's RSA keys and AES message decryption.

* :mod:`pyado_agent.protocol` - the ``distributedtask`` agent endpoints
  (registration, sessions, messages, job requests) as plain functions.
* :class:`AgentSession` / :class:`AgentJob` - the message loop on top of them.
* :func:`register_agent` / :func:`delete_agent` - manage agents in an
  :class:`pyado.AgentPool`.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from pyado_agent.protocol import (
    JOB_REQUEST_MESSAGE_TYPE,
    AgentAccessToken,
    AgentAuthorization,
    AgentJobRequestMessage,
    AgentMessage,
    AgentPublicKey,
    AgentRegistration,
    AgentSessionId,
    AgentSessionInfo,
    JobRequestResult,
    SessionEncryptionKey,
    TaskAgentJobRequest,
    decrypt_message_body,
    decrypt_session_key,
    delete_agent_message,
    delete_agent_session,
    generate_agent_keypair,
    get_agent_message,
    make_agent_public_key,
    make_client_assertion,
    parse_job_request,
    patch_job_request,
    post_agent,
    post_agent_access_token,
    post_agent_session,
    post_job_completed,
    private_key_from_pem,
    private_key_to_pem,
)
from pyado_agent.registration import delete_agent, register_agent
from pyado_agent.session import AgentJob, AgentMessageEnvelope, AgentSession

__all__ = [
    "JOB_REQUEST_MESSAGE_TYPE",
    "AgentAccessToken",
    "AgentAuthorization",
    "AgentJob",
    "AgentJobRequestMessage",
    "AgentMessage",
    "AgentMessageEnvelope",
    "AgentPublicKey",
    "AgentRegistration",
    "AgentSession",
    "AgentSessionId",
    "AgentSessionInfo",
    "JobRequestResult",
    "SessionEncryptionKey",
    "TaskAgentJobRequest",
    "decrypt_message_body",
    "decrypt_session_key",
    "delete_agent",
    "delete_agent_message",
    "delete_agent_session",
    "generate_agent_keypair",
    "get_agent_message",
    "make_agent_public_key",
    "make_client_assertion",
    "parse_job_request",
    "patch_job_request",
    "post_agent",
    "post_agent_access_token",
    "post_agent_session",
    "post_job_completed",
    "private_key_from_pem",
    "private_key_to_pem",
    "register_agent",
]
