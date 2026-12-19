"""Tests for pyado_agent AgentSession, AgentJob and agent registration."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import base64
import json
import os
from unittest.mock import MagicMock, call, patch
from uuid import UUID, uuid4

import pytest
from cryptography.hazmat.primitives import hashes, padding
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

import pyado_agent
from pyado.exceptions import (
    AzureDevOpsConflictError,
    AzureDevOpsHttpError,
)
from pyado.oop import AgentPool
from pyado_agent import (
    AgentJob,
    AgentMessageEnvelope,
    AgentSession,
    protocol,
)
from pyado_agent import session as agent_session_module
from pyado_agent.protocol import (
    AgentAccessToken,
    AgentMessage,
    AgentRegistration,
    AgentSessionInfo,
    JobRequestResult,
    TaskAgentJobRequest,
)
from tests.oop.conftest import _api_call, _make_service
from tests.oop.test_agent_oop import _pool_info

AUTH_URL = "https://vssps.dev.azure.com/org/_apis/oauth2/token"
CLIENT_ID = uuid4()
FAKE_TOKEN = "fake-bearer"


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    """Return one keypair shared by the module (generation is slow).

    Returns:
        A fresh RSA private key.
    """
    return pyado_agent.generate_agent_keypair()


def _registration() -> AgentRegistration:
    return AgentRegistration.model_validate(
        {
            "id": 7,
            "name": "a1",
            "version": "1.0",
            "authorization": {
                "clientId": str(CLIENT_ID),
                "authorizationUrl": AUTH_URL,
                "publicKey": {"exponent": "AQAB", "modulus": "AA=="},
            },
        }
    )


def _pool() -> AgentPool:
    return AgentPool(_make_service().org, _api_call(), _pool_info())


def _wrap(key: rsa.RSAPrivateKey, aes_key: bytes) -> str:
    algorithm = hashes.SHA1()  # ruff: ignore[suspicious-insecure-hash-usage]
    wrapped = key.public_key().encrypt(
        aes_key,
        asym_padding.OAEP(
            mgf=asym_padding.MGF1(algorithm), algorithm=algorithm, label=None
        ),
    )
    return base64.b64encode(wrapped).decode()


def _encrypt(aes_key: bytes, text: str) -> tuple[str, str]:
    iv = os.urandom(16)
    padder = padding.PKCS7(algorithms.AES.block_size).padder()
    padded = padder.update(text.encode()) + padder.finalize()
    encryptor = Cipher(algorithms.AES(aes_key), modes.CBC(iv)).encryptor()
    body = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(iv).decode(), base64.b64encode(body).decode()


class FakeClock:
    """Manually advanced time source."""

    def __init__(self) -> None:
        """Start at a fixed epoch."""
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _open(
    key: rsa.RSAPrivateKey,
    *,
    encryption_key: dict[str, object] | None,
    clock: FakeClock | None = None,
    expires_in: int = 3600,
) -> tuple[AgentSession, MagicMock, MagicMock]:
    """Open a session with the HTTP-level raw calls patched."""
    info = AgentSessionInfo.model_validate(
        {"sessionId": str(uuid4()), "encryptionKey": encryption_key}
    )
    token = AgentAccessToken(access_token=FAKE_TOKEN, expires_in=expires_in)
    with (
        patch.object(protocol, "post_agent_access_token", return_value=token) as tok,
        patch.object(protocol, "post_agent_session", return_value=info) as sess,
    ):
        session = AgentSession(
            pool_call=_api_call(),
            registration=_registration(),
            key=key,
            clock=clock or FakeClock(),
        )
        session._open()
    return session, tok, sess


class TestRegistration:
    def test_register_agent_delegates_to_raw(self, key: rsa.RSAPrivateKey) -> None:
        pool = _pool()
        with patch.object(
            protocol, "post_agent", return_value=_registration()
        ) as post_agent:
            result = pyado_agent.register_agent(pool, "a1", key, labels=["x"])
        assert result.id == 7
        kwargs = post_agent.call_args.kwargs
        assert kwargs["name"] == "a1"
        assert kwargs["labels"] == ["x"]
        assert kwargs["public_key"] == pyado_agent.make_agent_public_key(key)
        assert pool.pool_api_call is pool._pool_api_call

    def test_delete_agent(self) -> None:
        pool = _pool()
        with patch.object(protocol, "delete_agent") as delete:
            pyado_agent.delete_agent(pool, 7)
        delete.assert_called_once_with(pool.pool_api_call, 7)


class TestConstruction:
    @pytest.mark.parametrize(
        "authorization",
        [
            None,
            {"publicKey": {"exponent": "AQAB", "modulus": "AA=="}},
            {
                "clientId": str(CLIENT_ID),
                "publicKey": {"exponent": "AQAB", "modulus": "AA=="},
            },
        ],
    )
    def test_requires_client_information(
        self, key: rsa.RSAPrivateKey, authorization: dict[str, object] | None
    ) -> None:
        registration = AgentRegistration.model_validate(
            {"id": 1, "name": "a", "authorization": authorization}
        )
        with pytest.raises(ValueError, match="client_id"):
            AgentSession(pool_call=_api_call(), registration=registration, key=key)

    def test_session_id_requires_open_session(self, key: rsa.RSAPrivateKey) -> None:
        session = AgentSession(
            pool_call=_api_call(), registration=_registration(), key=key
        )
        with pytest.raises(RuntimeError, match="not open"):
            _ = session.session_id

    def test_open_classmethod(self, key: rsa.RSAPrivateKey) -> None:
        info = AgentSessionInfo.model_validate({"sessionId": str(uuid4())})
        with (
            patch.object(
                protocol,
                "post_agent_access_token",
                return_value=AgentAccessToken(access_token=FAKE_TOKEN),
            ),
            patch.object(protocol, "post_agent_session", return_value=info),
        ):
            session = AgentSession.open(_pool(), _registration(), key)
        assert session.session_id == info.session_id


class TestOpenRetry:
    @staticmethod
    def _session(key: rsa.RSAPrivateKey, sleep: MagicMock) -> AgentSession:
        return AgentSession(
            pool_call=_api_call(),
            registration=_registration(),
            key=key,
            sleep=sleep,
        )

    def test_retries_until_queue_exists(self, key: rsa.RSAPrivateKey) -> None:
        info = AgentSessionInfo.model_validate({"sessionId": str(uuid4())})
        not_ready = AzureDevOpsHttpError(500, "TF400808: No message queue found")
        sleep = MagicMock()
        session = self._session(key, sleep)
        with (
            patch.object(
                protocol,
                "post_agent_access_token",
                return_value=AgentAccessToken(access_token=FAKE_TOKEN),
            ),
            patch.object(
                protocol, "post_agent_session", side_effect=[not_ready, not_ready, info]
            ) as post,
        ):
            session._open_with_retry()
        assert post.call_count == 3
        assert sleep.call_count == 3  # settle wait + two queue retries
        assert session.session_id == info.session_id

    def test_waits_for_the_queue_before_the_first_open(
        self, key: rsa.RSAPrivateKey
    ) -> None:
        info = AgentSessionInfo.model_validate({"sessionId": str(uuid4())})
        sleep = MagicMock()
        session = self._session(key, sleep)
        with (
            patch.object(
                protocol,
                "post_agent_access_token",
                return_value=AgentAccessToken(access_token=FAKE_TOKEN),
            ),
            patch.object(protocol, "post_agent_session", return_value=info),
        ):
            session._open_with_retry()
        sleep.assert_called_once_with(agent_session_module._QUEUE_SETTLE_SECONDS)

    def test_conflict_waits_for_the_orphan_session_to_expire(
        self, key: rsa.RSAPrivateKey
    ) -> None:
        info = AgentSessionInfo.model_validate({"sessionId": str(uuid4())})
        conflict = AzureDevOpsConflictError(409, "already has an active session")
        sleep = MagicMock()
        session = self._session(key, sleep)
        with (
            patch.object(
                protocol,
                "post_agent_access_token",
                return_value=AgentAccessToken(access_token=FAKE_TOKEN),
            ),
            patch.object(
                protocol, "post_agent_session", side_effect=[conflict, conflict, info]
            ) as post,
        ):
            session._open_with_retry()
        assert post.call_count == 3
        assert (
            sleep.call_args_list[1:]
            == [call(agent_session_module._CONFLICT_RETRY_SECONDS)] * 2
        )
        assert session.session_id == info.session_id

    def test_persistent_conflict_is_raised(self, key: rsa.RSAPrivateKey) -> None:
        conflict = AzureDevOpsConflictError(409, "already has an active session")
        session = self._session(key, MagicMock())
        with (
            patch.object(
                protocol,
                "post_agent_access_token",
                return_value=AgentAccessToken(access_token=FAKE_TOKEN),
            ),
            patch.object(protocol, "post_agent_session", side_effect=conflict) as post,
            pytest.raises(AzureDevOpsConflictError),
        ):
            session._open_with_retry()
        assert post.call_count == agent_session_module._OPEN_ATTEMPTS

    def test_other_errors_are_not_retried(self, key: rsa.RSAPrivateKey) -> None:
        sleep = MagicMock()
        session = self._session(key, sleep)
        with (
            patch.object(
                protocol,
                "post_agent_access_token",
                return_value=AgentAccessToken(access_token=FAKE_TOKEN),
            ),
            patch.object(
                protocol,
                "post_agent_session",
                side_effect=AzureDevOpsHttpError(500, "something else"),
            ) as post,
            pytest.raises(AzureDevOpsHttpError),
        ):
            session._open_with_retry()
        assert post.call_count == 1

    def test_gives_up_after_the_last_attempt(self, key: rsa.RSAPrivateKey) -> None:
        sleep = MagicMock()
        session = self._session(key, sleep)
        not_ready = AzureDevOpsHttpError(500, "TF400808: No message queue found")
        with (
            patch.object(
                protocol,
                "post_agent_access_token",
                return_value=AgentAccessToken(access_token=FAKE_TOKEN),
            ),
            patch.object(protocol, "post_agent_session", side_effect=not_ready) as post,
            pytest.raises(AzureDevOpsHttpError),
        ):
            session._open_with_retry()
        assert post.call_count == agent_session_module._OPEN_ATTEMPTS


class TestPolling:
    def test_decrypts_and_acknowledges(self, key: rsa.RSAPrivateKey) -> None:
        aes_key = os.urandom(32)
        session, _, _ = _open(
            key, encryption_key={"encrypted": True, "value": _wrap(key, aes_key)}
        )
        iv, body = _encrypt(aes_key, '{"a": 1}')
        message = AgentMessage(message_id=5, message_type="T", iv=iv, body=body)
        with (
            patch.object(protocol, "get_agent_message", return_value=message) as get,
            patch.object(protocol, "delete_agent_message") as delete,
        ):
            envelope = session.poll()
            session.poll()
        assert envelope is not None
        assert (envelope.message_id, envelope.message_type) == (5, "T")
        assert envelope.body == '{"a": 1}'
        assert delete.call_args.args[2] == 5
        assert get.call_args_list[0].kwargs["last_message_id"] is None
        assert get.call_args_list[1].kwargs["last_message_id"] == 5

    def test_plaintext_when_not_encrypted(self, key: rsa.RSAPrivateKey) -> None:
        session, _, _ = _open(key, encryption_key=None)
        message = AgentMessage(message_id=1, message_type="T", body="plain")
        with (
            patch.object(protocol, "get_agent_message", return_value=message),
            patch.object(protocol, "delete_agent_message"),
        ):
            envelope = session.poll()
        assert envelope is not None
        assert envelope.body == "plain"

    def test_unencrypted_key_flag_means_no_decryption(
        self, key: rsa.RSAPrivateKey
    ) -> None:
        session, _, _ = _open(key, encryption_key={"encrypted": False, "value": "x"})
        message = AgentMessage(message_id=1, message_type="T")
        with (
            patch.object(protocol, "get_agent_message", return_value=message),
            patch.object(protocol, "delete_agent_message"),
        ):
            envelope = session.poll()
        assert envelope is not None
        assert not envelope.body

    def test_empty_poll(self, key: rsa.RSAPrivateKey) -> None:
        session, _, _ = _open(key, encryption_key=None)
        with patch.object(protocol, "get_agent_message", return_value=None):
            assert session.poll() is None

    def test_iter_messages_skips_empty_polls(self, key: rsa.RSAPrivateKey) -> None:
        session, _, _ = _open(key, encryption_key=None)
        message = AgentMessage(message_id=1, message_type="T", body="b")
        with (
            patch.object(protocol, "get_agent_message", side_effect=[None, message]),
            patch.object(protocol, "delete_agent_message"),
        ):
            first = next(session.iter_messages())
        assert first.message_id == 1

    def test_iter_jobs_filters_message_types(self, key: rsa.RSAPrivateKey) -> None:
        session, _, _ = _open(key, encryption_key=None)
        job_body = json.dumps({"requestId": 9, "jobId": str(uuid4())})
        envelopes = [
            AgentMessageEnvelope(1, "JobCancellation", "{}"),
            AgentMessageEnvelope(2, pyado_agent.JOB_REQUEST_MESSAGE_TYPE, job_body),
        ]
        with patch.object(session, "iter_messages", return_value=iter(envelopes)):
            jobs = list(session.iter_jobs())
        assert [job.request_id for job in jobs] == [9]


class TestTokenRefresh:
    def test_refreshes_only_when_near_expiry(self, key: rsa.RSAPrivateKey) -> None:
        clock = FakeClock()
        session, tok, _ = _open(key, encryption_key=None, clock=clock, expires_in=3600)
        assert tok.call_count == 1
        with (
            patch.object(protocol, "get_agent_message", return_value=None),
            patch.object(
                protocol,
                "post_agent_access_token",
                return_value=AgentAccessToken(access_token=FAKE_TOKEN, expires_in=3600),
            ) as refresh,
        ):
            clock.now += 3000  # well before expiry - 60 s
            session.poll()
            assert refresh.call_count == 0
            clock.now += 600  # inside the refresh margin
            session.poll()
            assert refresh.call_count == 1


class TestJobs:
    def _job(self, key: rsa.RSAPrivateKey, *, lock: UUID | None) -> AgentJob:
        session, _, _ = _open(key, encryption_key=None)
        body = {"requestId": 9, "jobId": str(uuid4())}
        if lock is not None:
            body["lockToken"] = str(lock)
        return AgentJob(session, pyado_agent.parse_job_request(json.dumps(body)))

    def test_renew_extends_lock(self, key: rsa.RSAPrivateKey) -> None:
        lock = uuid4()
        job = self._job(key, lock=lock)
        record = TaskAgentJobRequest(request_id=9)
        with patch.object(
            protocol, "patch_job_request", return_value=record
        ) as patch_job:
            assert job.renew() is record
        kwargs = patch_job.call_args.kwargs
        assert kwargs["lock_token"] == lock
        assert kwargs["agent_id"] == 7
        assert kwargs["locked_until"] is not None
        assert "result" not in kwargs

    def test_finish_reports_result(self, key: rsa.RSAPrivateKey) -> None:
        job = self._job(key, lock=uuid4())
        record = TaskAgentJobRequest(request_id=9)
        with patch.object(
            protocol, "patch_job_request", return_value=record
        ) as patch_job:
            assert job.finish(JobRequestResult.SUCCEEDED) is record
        kwargs = patch_job.call_args.kwargs
        assert kwargs["result"] is JobRequestResult.SUCCEEDED
        assert kwargs["finish_time"] is not None

    def test_missing_lock_token_defaults_to_nil_guid(
        self, key: rsa.RSAPrivateKey
    ) -> None:
        job = self._job(key, lock=None)
        with patch.object(
            protocol,
            "patch_job_request",
            return_value=TaskAgentJobRequest(request_id=9),
        ) as patch_job:
            job.renew()
        assert patch_job.call_args.kwargs["lock_token"] == UUID(int=0)


class TestClose:
    def test_context_manager_closes_once(self, key: rsa.RSAPrivateKey) -> None:
        session, _, _ = _open(key, encryption_key=None)
        with patch.object(protocol, "delete_agent_session") as delete:
            with session as entered:
                assert entered is session
            session.close()
        delete.assert_called_once()
