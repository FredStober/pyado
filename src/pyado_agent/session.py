"""Self-hosted agent message loop: sessions, messages and jobs."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from types import TracebackType
from typing import TYPE_CHECKING, Self
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric import rsa

from pyado import raw
from pyado.exceptions import (
    AzureDevOpsConflictError,
    AzureDevOpsHttpError,
)
from pyado.raw import ApiCall
from pyado_agent import protocol
from pyado_agent.protocol import (
    JOB_REQUEST_MESSAGE_TYPE,
    AgentJobRequestMessage,
    AgentRegistration,
    AgentSessionId,
    AgentSessionInfo,
    JobRequestResult,
    TaskAgentJobRequest,
)

if TYPE_CHECKING:
    from pyado.oop import AgentPool

__all__ = ["AgentJob", "AgentMessageEnvelope", "AgentSession"]

#: Refresh the OAuth token this many seconds before it expires.
_TOKEN_REFRESH_MARGIN_SECONDS = 60
_LOCK_EXTENSION = timedelta(minutes=10)
_NIL_LOCK = UUID(int=0)
#: Pause before the first open so the agent's message queue exists (1 s was
#: enough in live runs; this leaves headroom).
_QUEUE_SETTLE_SECONDS = 2.0
#: An orphaned session expires after ~61 s: 2 s per queue retry and 5 s per
#: conflict retry over this many attempts comfortably cover that.
_OPEN_ATTEMPTS = 25
_OPEN_RETRY_SECONDS = 2.0
_CONFLICT_RETRY_SECONDS = 5.0
_QUEUE_NOT_READY = "No message queue found"


class AgentMessageEnvelope:
    """A decrypted pool message.

    Attributes:
        message_id: Server id of the message.
        message_type: E.g. ``"PipelineAgentJobRequest"`` or
            ``"JobCancellation"``.
        body: Decrypted body text, normally JSON.
    """

    def __init__(self, message_id: int, message_type: str, body: str) -> None:
        """Construct the envelope.

        Args:
            message_id: Server id of the message.
            message_type: Message type name.
            body: Decrypted body text.
        """
        self.message_id = message_id
        self.message_type = message_type
        self.body = body


class AgentJob:
    """A job received by an :class:`AgentSession`.

    **Why it exists:** bundles the job message with the lock calls so a
    worker can write ``job.renew()`` and ``job.finish(result)``.  It does not
    run anything: execute the steps yourself and report progress with
    :class:`~pyado.oop.TimelineSession` or the ``raw`` timeline/log calls
    (the plan and timeline ids are in :attr:`message`).

    Attributes:
        message: The decoded ``PipelineAgentJobRequest``.
    """

    def __init__(
        self, session: "AgentSession", message: AgentJobRequestMessage
    ) -> None:
        """Construct the job.

        Args:
            session: The session that received the job.
            message: The decoded job message.
        """
        self._session = session
        self.message = message

    @property
    def request_id(self) -> int:
        """Server id of the job request."""
        return self.message.request_id

    def renew(self) -> TaskAgentJobRequest:
        """Extend the job lock by ten minutes; call this periodically.

        Returns:
            The updated job request record.
        """
        return self._session.renew_job(self.message)

    def finish(self, result: JobRequestResult) -> TaskAgentJobRequest:
        """Report the final result and release the job.

        Args:
            result: How the job ended.

        Returns:
            The updated job request record.
        """
        return self._session.finish_job(self.message, result)


class AgentSession:
    """An authenticated, open message session of one registered agent.

    **ADO concept:** a self-hosted agent authenticates with an RSA keypair,
    opens a *session* on its pool and long-polls the pool for messages.  Job
    messages arrive AES-encrypted; this class unwraps the session key, decrypts
    each message, acknowledges it, and refreshes the OAuth token when needed.

    **Why it exists:** it is the pragmatic core of a custom agent.  It stops at
    the job boundary: running tasks is up to the caller.

    Obtain one with :meth:`open`; use it as a context manager so the session
    is closed::

        registration = register_agent(pool, "my-agent", key)
        with AgentSession.open(pool, registration, key) as session:
            for job in session.iter_jobs():
                ...  # run the steps, then
                job.finish(JobRequestResult.SUCCEEDED)
    """

    def __init__(
        self,
        *,
        pool_call: ApiCall,
        registration: AgentRegistration,
        key: rsa.RSAPrivateKey,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Construct the session object; use :meth:`open` instead.

        Args:
            pool_call: Pool-level call (its session is replaced by the
                agent's own bearer session).
            registration: Result of :func:`pyado_agent.register_agent`.
            key: The private key the agent registered with.
            clock: Time source (epoch seconds), replaceable in tests.
            sleep: Delay function used between open retries, replaceable in
                tests.

        Raises:
            ValueError: If the registration lacks OAuth client information.
        """
        authorization = registration.authorization
        if (
            authorization is None
            or authorization.client_id is None
            or authorization.authorization_url is None
        ):
            message = "registration has no client_id / authorization_url"
            raise ValueError(message)
        self._registration = registration
        self._client_id = authorization.client_id
        self._authorization_url = authorization.authorization_url.unicode_string()
        self._key = key
        self._clock = clock
        self._sleep = sleep
        self._base_call = pool_call
        self._call = pool_call
        self._token_expiry = 0.0
        self._info: AgentSessionInfo | None = None
        self._aes_key: bytes | None = None
        self._last_message_id: int | None = None

    @classmethod
    def open(
        cls,
        pool: "AgentPool",
        registration: AgentRegistration,
        key: rsa.RSAPrivateKey,
    ) -> "AgentSession":
        """Authenticate as the agent and open a message session.

        Args:
            pool: The pool the agent is registered in.
            registration: Result of :func:`pyado_agent.register_agent`.
            key: The private key the agent registered with.

        Returns:
            An open session.
        """
        session = cls(pool_call=pool.pool_api_call, registration=registration, key=key)
        session._open_with_retry()
        return session

    def _open_with_retry(self) -> None:
        """Open the session, waiting for the agent's message queue to exist.

        A freshly registered agent gets its server-side message queue a moment
        later.  Opening a session before that fails with HTTP 500
        ``TF400808: No message queue found`` *and still creates a session*
        whose id the server never reveals (it ignores a client-chosen id, and
        sessions cannot be listed).  That orphan blocks every further open of
        the agent with HTTP 409 until it expires after about a minute, and
        deleting by any known id does not remove it.  So the open first waits
        for the queue to settle, which avoids the orphan; if a 500 or a 409
        happens anyway, it is retried until the budget is used up.  The last
        attempt's error, including a persistent 409, propagates.

        Raises:
            AzureDevOpsHttpError: At once for any error other than a missing
                queue or a 409.
        """
        self._sleep(_QUEUE_SETTLE_SECONDS)
        for _ in range(_OPEN_ATTEMPTS - 1):
            try:
                self._open()
            except AzureDevOpsConflictError:
                self._sleep(_CONFLICT_RETRY_SECONDS)
            except AzureDevOpsHttpError as ex:
                if _QUEUE_NOT_READY not in ex.message:
                    raise
                self._sleep(_OPEN_RETRY_SECONDS)
            else:
                return
        self._open()

    def _open(self) -> None:
        """Open the server-side session and unwrap its AES key."""
        call = self._authenticated_call()
        self._info = protocol.post_agent_session(
            call,
            agent_id=self._registration.id,
            agent_name=self._registration.name,
            agent_version=self._registration.version,
        )
        wrapped = self._info.encryption_key
        if wrapped is not None and wrapped.encrypted:
            self._aes_key = protocol.decrypt_session_key(self._key, wrapped.value)

    def _authenticated_call(self) -> ApiCall:
        """Return the pool call, refreshing the bearer token when due.

        Returns:
            A pool-level call that carries a valid agent token.
        """
        now = self._clock()
        if now >= self._token_expiry - _TOKEN_REFRESH_MARGIN_SECONDS:
            token = protocol.post_agent_access_token(
                self._authorization_url, self._client_id, self._key
            )
            self._token_expiry = now + token.expires_in
            self._call = self._base_call.model_copy(
                update={"session": raw.get_session(bearer_token=token.access_token)}
            )
        return self._call

    @property
    def session_id(self) -> AgentSessionId:
        """Server id of the open session.

        Raises:
            RuntimeError: If the session is not open.
        """
        if self._info is None:
            message = "session is not open"
            raise RuntimeError(message)
        return self._info.session_id

    def poll(self) -> AgentMessageEnvelope | None:
        """Wait for one message and acknowledge it.

        Returns:
            The decrypted message, or ``None`` if the long-poll came back
            empty (call again).
        """
        call = self._authenticated_call()
        message = protocol.get_agent_message(
            call, self.session_id, last_message_id=self._last_message_id
        )
        if message is None:
            return None
        body = message.body or ""
        if self._aes_key is not None and message.iv and message.body:
            body = protocol.decrypt_message_body(
                self._aes_key, message.iv, message.body
            )
        protocol.delete_agent_message(call, self.session_id, message.message_id)
        self._last_message_id = message.message_id
        return AgentMessageEnvelope(message.message_id, message.message_type, body)

    def iter_messages(self) -> Iterator[AgentMessageEnvelope]:
        """Poll forever, yielding every non-empty message.

        Yields:
            Each decrypted message in arrival order.
        """
        while True:
            envelope = self.poll()
            if envelope is not None:
                yield envelope

    def iter_jobs(self) -> Iterator[AgentJob]:
        """Poll forever, yielding job requests and skipping other messages.

        Yields:
            An :class:`AgentJob` per ``PipelineAgentJobRequest`` message.
        """
        for envelope in self.iter_messages():
            if envelope.message_type == JOB_REQUEST_MESSAGE_TYPE:
                yield AgentJob(self, protocol.parse_job_request(envelope.body))

    @staticmethod
    def _lock_token(message: AgentJobRequestMessage) -> UUID:
        """Return the job's lock token; the nil GUID when none was sent.

        Returns:
            The lock token the reference agent would send.
        """
        return message.lock_token if message.lock_token is not None else _NIL_LOCK

    def renew_job(self, message: AgentJobRequestMessage) -> TaskAgentJobRequest:
        """Extend the lock of a job by ten minutes.

        Args:
            message: The job message.

        Returns:
            The updated job request record.
        """
        return protocol.patch_job_request(
            self._authenticated_call(),
            request_id=message.request_id,
            lock_token=self._lock_token(message),
            agent_id=self._registration.id,
            locked_until=datetime.now(UTC) + _LOCK_EXTENSION,
        )

    def finish_job(
        self, message: AgentJobRequestMessage, result: JobRequestResult
    ) -> TaskAgentJobRequest:
        """Report the final result of a job.

        Args:
            message: The job message.
            result: How the job ended.

        Returns:
            The updated job request record.
        """
        return protocol.patch_job_request(
            self._authenticated_call(),
            request_id=message.request_id,
            lock_token=self._lock_token(message),
            agent_id=self._registration.id,
            finish_time=datetime.now(UTC),
            result=result,
        )

    def close(self) -> None:
        """Close the server-side session (safe to call twice)."""
        if self._info is None:
            return
        protocol.delete_agent_session(self._authenticated_call(), self._info.session_id)
        self._info = None

    def __enter__(self) -> Self:
        """Return self for ``with`` use.

        Returns:
            This session.
        """
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Close the session on leaving the ``with`` block."""
        self.close()
