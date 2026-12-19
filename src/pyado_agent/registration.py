"""Register and remove self-hosted agents in an agent pool."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from cryptography.hazmat.primitives.asymmetric import rsa

from pyado.oop import AgentPool
from pyado.raw import AgentId
from pyado_agent import protocol
from pyado_agent.protocol import AgentRegistration

__all__ = ["delete_agent", "register_agent"]


def register_agent(
    pool: AgentPool,
    name: str,
    key: rsa.RSAPrivateKey,
    *,
    version: str = "4.268.0",
    os_description: str = "pyado agent",
    labels: list[str] | None = None,
    system_capabilities: dict[str, str] | None = None,
    user_capabilities: dict[str, str] | None = None,
) -> AgentRegistration:
    """Register a new self-hosted agent in *pool*.

    Needs a credential that may manage the pool.  Keep *key* (see
    :func:`pyado_agent.generate_agent_keypair`): the agent authenticates with it
    afterwards, and the server never sees the private half.

    Args:
        pool: Pool to register the agent in.
        name: Agent name, unique in the pool.
        key: The agent's RSA private key.
        version: Agent version string to report.
        os_description: Free-text OS description.
        labels: Optional labels.
        system_capabilities: Optional machine capabilities.
        user_capabilities: Optional user-defined capabilities.

    Returns:
        The registration, carrying the OAuth client id and token URL.
    """
    return protocol.post_agent(
        pool.pool_api_call,
        name=name,
        version=version,
        os_description=os_description,
        public_key=protocol.make_agent_public_key(key),
        labels=labels,
        system_capabilities=system_capabilities,
        user_capabilities=user_capabilities,
    )


def delete_agent(pool: AgentPool, agent_id: AgentId) -> None:
    """Remove an agent from *pool*.

    Args:
        pool: Pool the agent is registered in.
        agent_id: Agent to remove.
    """
    protocol.delete_agent(pool.pool_api_call, agent_id)
