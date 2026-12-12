"""Azure DevOps agent protocol: registration, sessions, messages and job requests.

These are the ``distributedtask`` endpoints a self-hosted agent (such as
``vsts-agent``) talks to.  They are **not** covered by the public REST
documentation; the layout follows the open-source agent
(``microsoft/azure-pipelines-agent``) and has not been verified against every
server version.  Treat the models as a best-effort subset: unknown fields are
kept (``extra="allow"``) so nothing the server sends is lost.

The flow is:

1. :func:`generate_agent_keypair` and :func:`post_agent` register an agent with
   a PAT that may manage the pool.  The response carries the OAuth client id
   and token endpoint.
2. :func:`post_agent_access_token` exchanges a signed client assertion for a
   bearer token (see :func:`make_client_assertion`).
3. :func:`post_agent_session` opens a session; the server returns an AES key
   wrapped to the agent's public key (:func:`decrypt_session_key`).
4. :func:`get_agent_message` long-polls for messages;
   :func:`decrypt_message_body` unwraps them and :func:`parse_job_request`
   turns a job message into :class:`AgentJobRequestMessage`.
5. :func:`delete_agent_message` acknowledges, :func:`patch_job_request` renews
   the job lock or reports the result.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import base64
import json
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from cryptography.hazmat.primitives import hashes, padding, serialization
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from pydantic import ConfigDict, Field, ValidationError

from pyado.raw._core import AdoBaseModel, AdoUrl, ApiCall, is_ado_url
from pyado.raw.pipelines.agent import AgentId, AgentInfo

__all__ = [
    "JOB_REQUEST_MESSAGE_TYPE",
    "AgentAccessToken",
    "AgentAuthorization",
    "AgentJobRequestMessage",
    "AgentMessage",
    "AgentPublicKey",
    "AgentRegistration",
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
]

AgentSessionId = UUID

JOB_REQUEST_MESSAGE_TYPE = "PipelineAgentJobRequest"

_SYSTEM_CONNECTION = "SystemVssConnection"
_BODY_EXCERPT = 40
_JOB_COMPLETED_EVENT = "JobCompleted"
_EVENT_API_VERSION = "7.1-preview.1"

_PROTOCOL_API_VERSION = "7.1"
_BITS_PER_BYTE = 8
_AES_KEY_LENGTHS = frozenset({16, 24, 32})
_DECRYPT_ERROR = "Agent message could not be decrypted"
_RSA_KEY_BITS = 2048
_RSA_PUBLIC_EXPONENT = 65537
_ASSERTION_LIFETIME_SECONDS = 300
_CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
#: Server-side hold time of the message long-poll is ~50 s; stay above it.
_LONG_POLL_TIMEOUT_SECONDS = 70


class JobRequestResult(StrEnum):
    """Result an agent reports for a finished job request."""

    SUCCEEDED = "succeeded"
    SUCCEEDED_WITH_ISSUES = "succeededWithIssues"
    FAILED = "failed"
    CANCELED = "canceled"
    ABANDONED = "abandoned"


class AgentPublicKey(AdoBaseModel):
    """RSA public key as sent to the server (big-endian, base64)."""

    exponent: str
    modulus: str


class AgentAuthorization(AdoBaseModel):
    """Authorization block of an agent (request and response share it)."""

    public_key: AgentPublicKey
    client_id: UUID | None = None
    authorization_url: AdoUrl | None = None


class _AgentRegistrationRequest(AdoBaseModel):
    """Body of ``POST pools/{id}/agents``."""

    name: str
    version: str
    os_description: str
    enabled: bool = True
    authorization: AgentAuthorization
    labels: list[str] = Field(default_factory=list)
    max_parallelism: int = 1
    user_capabilities: dict[str, str] = Field(default_factory=dict)
    system_capabilities: dict[str, str] = Field(default_factory=dict)


class AgentRegistration(AgentInfo):
    """Agent as returned by registration, including its OAuth identity."""

    model_config = ConfigDict(extra="allow")

    authorization: AgentAuthorization | None = None


class AgentAccessToken(AdoBaseModel):
    """OAuth token response for an agent."""

    access_token: str
    expires_in: int = 3600
    token_type: str | None = None


class SessionEncryptionKey(AdoBaseModel):
    """AES session key, RSA-wrapped to the agent's public key when encrypted."""

    encrypted: bool
    value: str


class _SessionAgentRef(AdoBaseModel):
    """Agent identity embedded in a session request."""

    id: AgentId
    name: str
    version: str | None = None


class _SessionRequest(AdoBaseModel):
    """Body of ``POST pools/{id}/sessions``."""

    session_id: AgentSessionId
    owner_name: str
    agent: _SessionAgentRef
    use_fips_encryption: bool = False


class AgentSessionInfo(AdoBaseModel):
    """An open message session."""

    model_config = ConfigDict(extra="allow")

    session_id: AgentSessionId
    encryption_key: SessionEncryptionKey | None = None
    owner_name: str | None = None


class AgentMessage(AdoBaseModel):
    """A message taken from the pool queue; ``body`` is still encrypted."""

    message_id: int
    message_type: str
    iv: str | None = None
    body: str | None = None


class TaskAgentJobRequest(AdoBaseModel):
    """Server-side record of a job request (lock, timing and result)."""

    model_config = ConfigDict(extra="allow")

    request_id: int
    locked_until: datetime | None = None
    finish_time: datetime | None = None
    result: str | None = None


class _JobRequestUpdate(AdoBaseModel):
    """Body of ``PATCH pools/{id}/jobrequests/{requestId}``."""

    request_id: int
    locked_until: datetime | None = None
    finish_time: datetime | None = None
    result: JobRequestResult | None = None


class _JobCompletedEvent(AdoBaseModel):
    """Body of the ``JobCompleted`` plan event."""

    name: str = _JOB_COMPLETED_EVENT
    job_id: UUID
    request_id: int
    result: JobRequestResult


class AgentJobRequestMessage(AdoBaseModel):
    """Decrypted ``PipelineAgentJobRequest`` message (key fields only).

    Everything else the server sends (``jobContainer``, ``workspace``, ...) is
    available through ``model_extra``.  The reference agent never reads a lock
    token (it always sends the nil GUID), so ``lock_token`` is normally absent.
    """

    model_config = ConfigDict(extra="allow")

    request_id: int
    job_id: UUID
    job_name: str | None = None
    lock_token: UUID | None = None
    locked_until: datetime | None = None
    plan: dict[str, Any] | None = None
    timeline: dict[str, Any] | None = None
    steps: list[dict[str, Any]] = Field(default_factory=list)
    variables: dict[str, Any] = Field(default_factory=dict)
    resources: dict[str, Any] | None = None

    def system_access_token(self) -> str | None:
        """Return the job's ``System.AccessToken``, if the message carries one.

        It sits in the ``SystemVssConnection`` service endpoint and is the only
        credential that may raise plan events such as ``JobCompleted``.

        Returns:
            The bearer token, or ``None`` when the endpoint or token is absent.
        """
        for endpoint in (self.resources or {}).get("endpoints", []):
            if endpoint.get("name") != _SYSTEM_CONNECTION:
                continue
            token = (
                endpoint.get("authorization", {})
                .get("parameters", {})
                .get("AccessToken")
            )
            return token if isinstance(token, str) else None
        return None


# -- crypto helpers ---------------------------------------------------------


def generate_agent_keypair() -> rsa.RSAPrivateKey:
    """Generate the 2048-bit RSA key an agent registers with.

    Returns:
        A new private key; keep it, the server only learns the public half.
    """
    return rsa.generate_private_key(
        public_exponent=_RSA_PUBLIC_EXPONENT, key_size=_RSA_KEY_BITS
    )


def private_key_to_pem(key: rsa.RSAPrivateKey) -> str:
    """Serialise a private key to unencrypted PKCS#8 PEM text.

    The key is **not encrypted**: anyone who reads the PEM can impersonate the
    agent.  Keep it in a secret store, or in a file that only the agent's user
    can read (mode ``0600``, inside a ``0700`` directory), and never commit or
    log it.

    Returns:
        The PEM text.  Store it with the same care as a password.
    """
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")


def private_key_from_pem(pem: str) -> rsa.RSAPrivateKey:
    """Load an RSA private key from PEM text.

    Only unencrypted PEM is accepted (the counterpart of
    :func:`private_key_to_pem`); see there for how to store it safely.

    Returns:
        The private key.

    Raises:
        TypeError: If the PEM holds a key that is not RSA.
    """
    key = serialization.load_pem_private_key(pem.encode("ascii"), password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        message = "agent key must be an RSA private key"
        raise TypeError(message)
    return key


def _int_to_b64(value: int) -> str:
    return base64.b64encode(
        value.to_bytes((value.bit_length() + 7) // 8, "big")
    ).decode("ascii")


def make_agent_public_key(key: rsa.RSAPrivateKey) -> AgentPublicKey:
    """Build the public-key block the server expects.

    Returns:
        Exponent and modulus as big-endian base64.
    """
    numbers = key.public_key().public_numbers()
    return AgentPublicKey(
        exponent=_int_to_b64(numbers.e), modulus=_int_to_b64(numbers.n)
    )


def decrypt_session_key(
    key: rsa.RSAPrivateKey, wrapped: str, *, use_sha256: bool = False
) -> bytes:
    """Unwrap the AES session key with the agent's RSA private key.

    Args:
        key: The agent's private key.
        wrapped: Base64 ``SessionEncryptionKey.value``.
        use_sha256: OAEP hash; SHA-1 by default (``useFipsEncryption`` sessions
            use SHA-256).

    Returns:
        The raw AES key.
    """
    algorithm = hashes.SHA256() if use_sha256 else hashes.SHA1()  # ruff: ignore[suspicious-insecure-hash-usage]
    return key.decrypt(
        base64.b64decode(wrapped),
        asym_padding.OAEP(
            mgf=asym_padding.MGF1(algorithm), algorithm=algorithm, label=None
        ),
    )


def decrypt_message_body(aes_key: bytes, iv: str, body: str) -> str:
    """Decrypt an AES-CBC (PKCS7) message body.

    The ADO agent protocol offers **no message authentication** (no MAC, no
    AEAD), so a decrypted body is only as trustworthy as the TLS channel that
    delivered it.  What this function does to limit the damage:

    * it checks the key, IV and ciphertext lengths before decrypting;
    * every failure (bad base64, bad padding, bad UTF-8) raises the same
      :class:`ValueError` with the same message, so the error cannot be used
      as a padding oracle.

    Args:
        aes_key: Key from :func:`decrypt_session_key`.
        iv: Base64 ``AgentMessage.iv``.
        body: Base64 ``AgentMessage.body``.

    Returns:
        The plaintext body, normally a JSON document.  The server prefixes
        it with a UTF-8 byte-order mark, which is removed.

    Raises:
        ValueError: If the message cannot be decrypted (the reason is
            deliberately not revealed).
    """
    try:
        return _decrypt_cbc(aes_key, iv, body)
    except ValueError:
        raise ValueError(_DECRYPT_ERROR) from None


def _decrypt_cbc(aes_key: bytes, iv: str, body: str) -> str:
    """Decrypt after checking key, IV and ciphertext lengths.

    Returns:
        The decoded plaintext.

    Raises:
        ValueError: On any malformed input or padding.
    """
    iv_bytes = base64.b64decode(iv, validate=True)
    cipher_bytes = base64.b64decode(body, validate=True)
    block = algorithms.AES.block_size // _BITS_PER_BYTE
    if (
        len(aes_key) not in _AES_KEY_LENGTHS
        or len(iv_bytes) != block
        or not cipher_bytes
        or len(cipher_bytes) % block
    ):
        raise ValueError(_DECRYPT_ERROR)
    decryptor = Cipher(algorithms.AES(aes_key), modes.CBC(iv_bytes)).decryptor()
    padded = decryptor.update(cipher_bytes) + decryptor.finalize()
    unpadder = padding.PKCS7(algorithms.AES.block_size).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode("utf-8-sig")


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def make_client_assertion(
    key: rsa.RSAPrivateKey,
    client_id: UUID,
    audience: str,
    *,
    now: datetime | None = None,
) -> str:
    """Build the RS256 JWT an agent presents to get an access token.

    Args:
        key: The agent's private key.
        client_id: OAuth client id from the registration response.
        audience: The registration's ``authorizationUrl``.
        now: Current time; defaults to the system clock.

    Returns:
        The compact-serialised signed JWT.
    """
    issued = int((now or datetime.now(UTC)).timestamp())
    header = {"alg": "RS256", "typ": "JWT"}
    claims = {
        "sub": str(client_id),
        "iss": str(client_id),
        "aud": audience,
        "nbf": issued,
        "exp": issued + _ASSERTION_LIFETIME_SECONDS,
        "jti": str(uuid4()),
    }
    signing_input = ".".join(
        _b64url(json.dumps(part, separators=(",", ":")).encode())
        for part in (header, claims)
    )
    signature = key.sign(
        signing_input.encode("ascii"), asym_padding.PKCS1v15(), hashes.SHA256()
    )
    return f"{signing_input}.{_b64url(signature)}"


# -- HTTP calls -------------------------------------------------------------


def post_agent(
    pool_api_call: ApiCall,
    *,
    name: str,
    version: str,
    os_description: str,
    public_key: AgentPublicKey,
    labels: list[str] | None = None,
    system_capabilities: dict[str, str] | None = None,
    user_capabilities: dict[str, str] | None = None,
) -> AgentRegistration:
    """Register a new agent in a pool.

    Needs a credential that may manage the pool (typically a PAT with
    *Agent Pools (read, manage)*).

    Args:
        pool_api_call: Pool-level call from ``get_agent_pool_api_call``.
        name: Agent name, unique within the pool.
        version: Agent version string to report.
        os_description: Free-text OS description.
        public_key: From :func:`make_agent_public_key`.
        labels: Optional agent labels.
        system_capabilities: Optional capabilities detected on the machine.
        user_capabilities: Optional user-defined capabilities.

    Returns:
        The registered agent with ``authorization.client_id`` and
        ``authorization.authorization_url`` filled in.
    """
    request = _AgentRegistrationRequest(
        name=name,
        version=version,
        os_description=os_description,
        authorization=AgentAuthorization(public_key=public_key),
        labels=labels or [],
        system_capabilities=system_capabilities or {},
        user_capabilities=user_capabilities or {},
    )
    result = pool_api_call.post(
        "agents",
        version=_PROTOCOL_API_VERSION,
        json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
    )
    return AgentRegistration.model_validate(result)


def delete_agent(pool_api_call: ApiCall, agent_id: AgentId) -> None:
    """Remove an agent from its pool.

    Args:
        pool_api_call: Pool-level call.
        agent_id: Agent to remove.
    """
    pool_api_call.delete("agents", agent_id, version=_PROTOCOL_API_VERSION)


def post_agent_access_token(
    authorization_url: str, client_id: UUID, key: rsa.RSAPrivateKey
) -> AgentAccessToken:
    """Exchange a signed client assertion for an agent bearer token.

    Args:
        authorization_url: ``authorization.authorization_url`` of the agent.
            It comes from the server, so it must be an Azure DevOps host.
        client_id: ``authorization.client_id`` of the agent.
        key: The agent's private key.

    Returns:
        The token and its lifetime in seconds.

    Raises:
        ValueError: If *authorization_url* is not an Azure DevOps URL; no
            assertion is sent in that case.
    """
    if not is_ado_url(authorization_url):
        err_msg = f"Refusing non-Azure DevOps authorization URL: {authorization_url}"
        raise ValueError(err_msg)
    assertion = make_client_assertion(key, client_id, authorization_url)
    result = ApiCall(url=authorization_url).post(
        data={
            "grant_type": "client_credentials",
            "client_assertion_type": _CLIENT_ASSERTION_TYPE,
            "client_assertion": assertion,
        },
        extra_headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    return AgentAccessToken.model_validate(result)


def post_agent_session(
    pool_api_call: ApiCall,
    *,
    agent_id: AgentId,
    agent_name: str,
    agent_version: str | None = None,
    owner_name: str | None = None,
    session_id: AgentSessionId | None = None,
) -> AgentSessionInfo:
    """Open a message session for an agent (needs the agent's own token).

    Args:
        pool_api_call: Pool-level call authenticated as the agent.
        agent_id: Registered agent id.
        agent_name: Registered agent name.
        agent_version: Version string to report.
        owner_name: Free-text owner shown in the UI; defaults to the name.
        session_id: Session id; a random one by default.

    Returns:
        The session, including the wrapped AES key.
    """
    request = _SessionRequest(
        session_id=session_id or uuid4(),
        owner_name=owner_name or agent_name,
        agent=_SessionAgentRef(id=agent_id, name=agent_name, version=agent_version),
    )
    result = pool_api_call.post(
        "sessions",
        version=_PROTOCOL_API_VERSION,
        json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
    )
    return AgentSessionInfo.model_validate(result)


def delete_agent_session(pool_api_call: ApiCall, session_id: AgentSessionId) -> None:
    """Close a message session.

    Args:
        pool_api_call: Pool-level call authenticated as the agent.
        session_id: Session to close.
    """
    pool_api_call.delete("sessions", session_id, version=_PROTOCOL_API_VERSION)


def get_agent_message(
    pool_api_call: ApiCall,
    session_id: AgentSessionId,
    *,
    last_message_id: int | None = None,
) -> AgentMessage | None:
    """Long-poll the pool for the next message.

    The server holds the request for about 50 seconds; this call raises the
    request timeout so that an idle poll returns ``None`` instead of failing.

    Args:
        pool_api_call: Pool-level call authenticated as the agent.
        session_id: Open session.
        last_message_id: Id of the last message handled, if any.

    Returns:
        The next message, or ``None`` when the poll timed out empty.
    """
    parameters: dict[str, int | str | bool] = {"sessionId": str(session_id)}
    if last_message_id is not None:
        parameters["lastMessageId"] = last_message_id
    patient_call = pool_api_call.model_copy(
        update={"timeout": _LONG_POLL_TIMEOUT_SECONDS}
    )
    result = patient_call.get(
        "messages", parameters=parameters, version=_PROTOCOL_API_VERSION
    )
    if result is None:
        return None
    return AgentMessage.model_validate(result)


def delete_agent_message(
    pool_api_call: ApiCall, session_id: AgentSessionId, message_id: int
) -> None:
    """Acknowledge (consume) a message.

    Args:
        pool_api_call: Pool-level call authenticated as the agent.
        session_id: Open session.
        message_id: ``AgentMessage.message_id``.
    """
    pool_api_call.delete(
        "messages",
        message_id,
        parameters={"sessionId": str(session_id)},
        version=_PROTOCOL_API_VERSION,
    )


def parse_job_request(body: str) -> AgentJobRequestMessage:
    """Parse the decrypted body of a ``PipelineAgentJobRequest`` message.

    Args:
        body: The decrypted message body.

    Returns:
        The typed job message.

    Raises:
        ValueError: If the body is not a valid job message.  The text names the
            start and end of the body, because the protocol is undocumented and
            a wrong envelope is otherwise hard to tell from bad JSON.
    """
    try:
        return AgentJobRequestMessage.model_validate_json(body)
    except ValidationError as ex:
        message = (
            f"not a valid job message ({len(body)} chars, "
            f"starts {body[:_BODY_EXCERPT]!r}, ends {body[-_BODY_EXCERPT:]!r}): {ex}"
        )
        raise ValueError(message) from ex


def patch_job_request(
    pool_api_call: ApiCall,
    *,
    request_id: int,
    lock_token: UUID,
    agent_id: AgentId,
    locked_until: datetime | None = None,
    finish_time: datetime | None = None,
    result: JobRequestResult | None = None,
) -> TaskAgentJobRequest:
    """Renew the lock of a job request, or finish it with a result.

    Renewal sends ``locked_until``; completion sends ``finish_time`` and
    ``result``.

    Args:
        pool_api_call: Pool-level call authenticated as the agent.
        request_id: ``AgentJobRequestMessage.request_id``.
        lock_token: ``AgentJobRequestMessage.lock_token``.
        agent_id: Agent holding the lock.
        locked_until: New lock expiry (renewal).
        finish_time: Completion time (completion).
        result: Final job result (completion).

    Returns:
        The updated job request record.
    """
    request = _JobRequestUpdate(
        request_id=request_id,
        locked_until=locked_until,
        finish_time=finish_time,
        result=result,
    )
    response = pool_api_call.patch(
        "jobrequests",
        request_id,
        parameters={"lockToken": str(lock_token), "agentId": agent_id},
        version=_PROTOCOL_API_VERSION,
        json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
    )
    return TaskAgentJobRequest.model_validate(response)


def post_job_completed(
    plan_api_call: ApiCall,
    *,
    job_id: UUID,
    request_id: int,
    result: JobRequestResult,
) -> None:
    """Raise the ``JobCompleted`` plan event that ends a job.

    Without it the plan keeps waiting for the job even after
    :func:`patch_job_request` released the request.  Authenticate with the
    job's own token (:meth:`AgentJobRequestMessage.system_access_token`), not a
    PAT.

    Args:
        plan_api_call: Plan-level call from ``get_plan_api_call``.
        job_id: ``AgentJobRequestMessage.job_id``.
        request_id: ``AgentJobRequestMessage.request_id``.
        result: How the job ended.
    """
    event = _JobCompletedEvent(job_id=job_id, request_id=request_id, result=result)
    plan_api_call.post(
        "events",
        version=_EVENT_API_VERSION,
        json=event.model_dump(mode="json", by_alias=True),
    )
