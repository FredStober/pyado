"""Tests for pyado_agent.protocol."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import base64
import json
import os
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
import requests
from cryptography.hazmat.primitives import hashes, padding, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from pyado.raw import ApiCall
from pyado_agent.protocol import (
    AgentAccessToken,
    AgentJobRequestMessage,
    AgentMessage,
    AgentRegistration,
    AgentSessionInfo,
    JobRequestResult,
    TaskAgentJobRequest,
    decrypt_message_body,
    decrypt_session_key,
    delete_agent,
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
from tests.conftest import _make_mock_response

AUTH_URL = "https://vssps.dev.azure.com/org/_apis/oauth2/token"


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    """Return one keypair shared by the module (generation is slow).

    Returns:
        A fresh RSA private key.
    """
    return generate_agent_keypair()


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _encrypt(aes_key: bytes, iv: bytes, text: str) -> str:
    padder = padding.PKCS7(algorithms.AES.block_size).padder()
    padded = padder.update(text.encode()) + padder.finalize()
    encryptor = Cipher(algorithms.AES(aes_key), modes.CBC(iv)).encryptor()
    return base64.b64encode(encryptor.update(padded) + encryptor.finalize()).decode()


class TestKeys:
    @staticmethod
    def test_pem_roundtrip(key: rsa.RSAPrivateKey) -> None:
        loaded = private_key_from_pem(private_key_to_pem(key))
        assert loaded.private_numbers() == key.private_numbers()

    @staticmethod
    def test_pem_rejects_non_rsa() -> None:
        pem = (
            ec.generate_private_key(ec.SECP256R1())
            .private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            .decode()
        )
        with pytest.raises(TypeError):
            private_key_from_pem(pem)

    @staticmethod
    def test_public_key_matches_numbers(key: rsa.RSAPrivateKey) -> None:
        public = make_agent_public_key(key)
        numbers = key.public_key().public_numbers()
        assert int.from_bytes(base64.b64decode(public.modulus), "big") == numbers.n
        assert int.from_bytes(base64.b64decode(public.exponent), "big") == numbers.e


class TestDecrypt:
    @staticmethod
    @pytest.mark.parametrize(
        ("use_sha256", "algorithm"),
        [
            (False, hashes.SHA1()),  # ruff: ignore[suspicious-insecure-hash-usage]
            (True, hashes.SHA256()),
        ],
    )
    def test_session_key(
        key: rsa.RSAPrivateKey, *, use_sha256: bool, algorithm: hashes.HashAlgorithm
    ) -> None:
        aes_key = os.urandom(32)
        wrapped = key.public_key().encrypt(
            aes_key,
            asym_padding.OAEP(
                mgf=asym_padding.MGF1(algorithm), algorithm=algorithm, label=None
            ),
        )
        result = decrypt_session_key(
            key, base64.b64encode(wrapped).decode(), use_sha256=use_sha256
        )
        assert result == aes_key

    @staticmethod
    def test_message_body_drops_byte_order_mark() -> None:
        aes_key, iv = os.urandom(32), os.urandom(16)
        body = _encrypt(aes_key, iv, "\ufeff{}")
        assert (
            decrypt_message_body(aes_key, base64.b64encode(iv).decode(), body) == "{}"
        )

    @staticmethod
    def test_message_body() -> None:
        aes_key, iv = os.urandom(32), os.urandom(16)
        body = _encrypt(aes_key, iv, '{"hello": "wörld"}')
        assert (
            decrypt_message_body(aes_key, base64.b64encode(iv).decode(), body)
            == '{"hello": "wörld"}'
        )

    @staticmethod
    @pytest.mark.parametrize(
        ("aes_key", "iv", "body"),
        [
            (
                os.urandom(5),
                base64.b64encode(os.urandom(16)).decode(),
                "AAAAAAAAAAAAAAAAAAAAAA==",
            ),
            (
                os.urandom(32),
                base64.b64encode(os.urandom(8)).decode(),
                "AAAAAAAAAAAAAAAAAAAAAA==",
            ),
            (os.urandom(32), base64.b64encode(os.urandom(16)).decode(), ""),
            (os.urandom(32), base64.b64encode(os.urandom(16)).decode(), "AAAA"),
            (os.urandom(32), "not base64!", "AAAAAAAAAAAAAAAAAAAAAA=="),
            # well-formed ciphertext, but the padding is garbage
            (
                os.urandom(32),
                base64.b64encode(os.urandom(16)).decode(),
                "AAAAAAAAAAAAAAAAAAAAAA==",
            ),
        ],
    )
    def test_message_body_failures_are_indistinguishable(
        aes_key: bytes, iv: str, body: str
    ) -> None:
        with pytest.raises(ValueError, match="could not be decrypted") as info:
            decrypt_message_body(aes_key, iv, body)
        assert info.value.__cause__ is None
        assert info.value.__suppress_context__


class TestClientAssertion:
    @staticmethod
    def test_claims_and_signature(key: rsa.RSAPrivateKey) -> None:
        client_id = uuid4()
        now = datetime(2024, 1, 1, tzinfo=UTC)
        token = make_client_assertion(key, client_id, AUTH_URL, now=now)
        header, claims, signature = token.split(".")
        assert json.loads(_b64d(header)) == {"alg": "RS256", "typ": "JWT"}
        decoded = json.loads(_b64d(claims))
        assert decoded["sub"] == decoded["iss"] == str(client_id)
        assert decoded["aud"] == AUTH_URL
        assert decoded["exp"] - decoded["nbf"] == 300
        key.public_key().verify(
            _b64d(signature),
            f"{header}.{claims}".encode(),
            asym_padding.PKCS1v15(),
            hashes.SHA256(),
        )

    @staticmethod
    def test_defaults_to_current_time(key: rsa.RSAPrivateKey) -> None:
        token = make_client_assertion(key, uuid4(), AUTH_URL)
        claims = json.loads(_b64d(token.split(".")[1]))
        assert abs(claims["nbf"] - datetime.now(UTC).timestamp()) < 5


class TestPostAgent:
    @staticmethod
    def test_registers_agent(api_call: ApiCall, key: rsa.RSAPrivateKey) -> None:
        client_id = uuid4()
        payload = {
            "id": 7,
            "name": "a1",
            "authorization": {
                "clientId": str(client_id),
                "authorizationUrl": AUTH_URL,
                "publicKey": {"exponent": "AQAB", "modulus": "AA=="},
            },
        }
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response(payload)
        ) as request:
            result = post_agent(
                api_call,
                name="a1",
                version="1.0",
                os_description="linux",
                public_key=make_agent_public_key(key),
            )
        assert isinstance(result, AgentRegistration)
        assert result.authorization is not None
        assert result.authorization.client_id == client_id
        sent = request.call_args.kwargs["json"]
        assert sent["name"] == "a1"
        assert sent["authorization"]["publicKey"]["exponent"] == "AQAB"
        assert sent["labels"] == []
        assert request.call_args.args[0] == "POST"

    @staticmethod
    def test_passes_optional_fields(api_call: ApiCall, key: rsa.RSAPrivateKey) -> None:
        with patch.object(
            requests.Session,
            "request",
            return_value=_make_mock_response({"id": 1, "name": "a"}),
        ) as request:
            post_agent(
                api_call,
                name="a",
                version="1",
                os_description="x",
                public_key=make_agent_public_key(key),
                labels=["l"],
                system_capabilities={"s": "1"},
                user_capabilities={"u": "2"},
            )
        sent = request.call_args.kwargs["json"]
        assert sent["labels"] == ["l"]
        assert sent["systemCapabilities"] == {"s": "1"}
        assert sent["userCapabilities"] == {"u": "2"}


class TestDeleteAgent:
    @staticmethod
    def test_sends_delete(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as request:
            delete_agent(api_call, 7)
        assert request.call_args.args[0] == "DELETE"
        assert request.call_args.kwargs["url"].endswith("/agents/7")


class TestAccessToken:
    @staticmethod
    def test_posts_form_encoded_assertion(key: rsa.RSAPrivateKey) -> None:
        payload = {"access_token": "tok", "expires_in": 120, "token_type": "Bearer"}
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response(payload)
        ) as request:
            result = post_agent_access_token(AUTH_URL, uuid4(), key)
        assert isinstance(result, AgentAccessToken)
        assert result.access_token == "tok"
        assert result.expires_in == 120
        kwargs = request.call_args.kwargs
        assert kwargs["headers"]["Content-Type"] == (
            "application/x-www-form-urlencoded"
        )
        assert kwargs["data"]["grant_type"] == "client_credentials"
        assert kwargs["data"]["client_assertion"].count(".") == 2

    @staticmethod
    def test_access_token_refuses_foreign_authorization_url(
        key: rsa.RSAPrivateKey,
    ) -> None:
        with (
            patch.object(requests.Session, "request") as request,
            pytest.raises(ValueError, match="Refusing"),
        ):
            post_agent_access_token("https://evil.example.com/token", uuid4(), key)
        request.assert_not_called()


class TestSession:
    @staticmethod
    def test_open_and_close(api_call: ApiCall) -> None:
        session_id = uuid4()
        payload = {
            "sessionId": str(session_id),
            "encryptionKey": {"encrypted": True, "value": "AA=="},
        }
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response(payload)
        ) as request:
            info = post_agent_session(api_call, agent_id=7, agent_name="a1")
        assert isinstance(info, AgentSessionInfo)
        assert info.session_id == session_id
        sent = request.call_args.kwargs["json"]
        assert sent["agent"] == {"id": 7, "name": "a1"}
        assert sent["ownerName"] == "a1"
        assert UUID(sent["sessionId"])

    @staticmethod
    def test_explicit_session_id_owner_and_version(api_call: ApiCall) -> None:
        session_id = uuid4()
        with patch.object(
            requests.Session,
            "request",
            return_value=_make_mock_response({"sessionId": str(session_id)}),
        ) as request:
            info = post_agent_session(
                api_call,
                agent_id=1,
                agent_name="a",
                agent_version="2",
                owner_name="me",
                session_id=session_id,
            )
        sent = request.call_args.kwargs["json"]
        assert sent["sessionId"] == str(session_id)
        assert sent["ownerName"] == "me"
        assert sent["agent"]["version"] == "2"
        assert info.encryption_key is None

    @staticmethod
    def test_delete(api_call: ApiCall) -> None:
        session_id = uuid4()
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as request:
            delete_agent_session(api_call, session_id)
        assert request.call_args.kwargs["url"].endswith(f"/sessions/{session_id}")


class TestMessages:
    @staticmethod
    def test_returns_message_with_long_timeout(api_call: ApiCall) -> None:
        payload = {"messageId": 3, "messageType": "X", "iv": "aXY=", "body": "Ym9keQ=="}
        session_id = uuid4()
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response(payload)
        ) as request:
            message = get_agent_message(api_call, session_id, last_message_id=2)
        assert isinstance(message, AgentMessage)
        assert message.message_id == 3
        kwargs = request.call_args.kwargs
        assert kwargs["timeout"] == 70
        assert kwargs["params"]["sessionId"] == str(session_id)
        assert kwargs["params"]["lastMessageId"] == 2
        assert api_call.timeout == 10

    @staticmethod
    def test_empty_poll_returns_none(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as request:
            assert get_agent_message(api_call, uuid4()) is None
        assert "lastMessageId" not in request.call_args.kwargs["params"]

    @staticmethod
    def test_delete_message(api_call: ApiCall) -> None:
        session_id = uuid4()
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as request:
            delete_agent_message(api_call, session_id, 3)
        assert request.call_args.kwargs["url"].endswith("/messages/3")
        assert request.call_args.kwargs["params"]["sessionId"] == str(session_id)


class TestJobs:
    @staticmethod
    def test_parse_job_request_keeps_extra_fields() -> None:
        job_id, lock = uuid4(), uuid4()
        body = json.dumps(
            {
                "requestId": 9,
                "jobId": str(job_id),
                "lockToken": str(lock),
                "workspace": {"clean": "all"},
            }
        )
        message = parse_job_request(body)
        assert isinstance(message, AgentJobRequestMessage)
        assert message.request_id == 9
        assert message.job_id == job_id
        assert message.lock_token == lock
        assert message.model_extra == {"workspace": {"clean": "all"}}

    @staticmethod
    def test_parse_job_request_names_the_body_on_failure() -> None:
        with pytest.raises(ValueError, match=r"starts '\\ufeffnot json'"):
            parse_job_request("\ufeffnot json")

    @staticmethod
    def test_patch_renew(api_call: ApiCall) -> None:
        lock = uuid4()
        until = datetime(2024, 1, 1, tzinfo=UTC)
        with patch.object(
            requests.Session,
            "request",
            return_value=_make_mock_response({"requestId": 9}),
        ) as request:
            result = patch_job_request(
                api_call,
                request_id=9,
                lock_token=lock,
                agent_id=7,
                locked_until=until,
            )
        assert isinstance(result, TaskAgentJobRequest)
        kwargs = request.call_args.kwargs
        assert request.call_args.args[0] == "PATCH"
        assert kwargs["params"]["lockToken"] == str(lock)
        assert kwargs["params"]["agentId"] == 7
        assert "lockedUntil" in kwargs["json"]
        assert "result" not in kwargs["json"]

    @staticmethod
    def test_patch_finish(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session,
            "request",
            return_value=_make_mock_response({"requestId": 9, "result": "failed"}),
        ) as request:
            result = patch_job_request(
                api_call,
                request_id=9,
                lock_token=uuid4(),
                agent_id=7,
                finish_time=datetime(2024, 1, 1, tzinfo=UTC),
                result=JobRequestResult.FAILED,
            )
        assert result.result == "failed"
        assert request.call_args.kwargs["json"]["result"] == "failed"


def _job_body(endpoints: Sequence[Mapping[str, object]] | None) -> str:
    resources = {} if endpoints is None else {"endpoints": endpoints}
    return json.dumps(
        {
            "requestId": 9,
            "jobId": str(uuid4()),
            "steps": [{"displayName": "s", "inputs": {"script": "echo hi"}}],
            "variables": {"System.Foo": {"value": "bar"}},
            "resources": resources,
        }
    )


class TestSystemAccessToken:
    @staticmethod
    def test_typed_steps_and_variables() -> None:
        message = parse_job_request(_job_body(None))
        assert message.steps[0]["displayName"] == "s"
        assert message.variables["System.Foo"] == {"value": "bar"}

    @staticmethod
    def test_reads_token_from_system_connection() -> None:
        endpoints = [
            {"name": "other", "authorization": {"parameters": {"AccessToken": "x"}}},
            {
                "name": "SystemVssConnection",
                "authorization": {"parameters": {"AccessToken": "jobtoken"}},
            },
        ]
        assert parse_job_request(_job_body(endpoints)).system_access_token() == (
            "jobtoken"
        )

    @staticmethod
    @pytest.mark.parametrize(
        "endpoints",
        [
            None,
            [],
            [{"name": "other"}],
            [{"name": "SystemVssConnection"}],
            [
                {
                    "name": "SystemVssConnection",
                    "authorization": {"parameters": {"AccessToken": 5}},
                }
            ],
        ],
    )
    def test_absent_token_is_none(
        endpoints: Sequence[Mapping[str, object]] | None,
    ) -> None:
        assert parse_job_request(_job_body(endpoints)).system_access_token() is None


class TestPostJobCompleted:
    @staticmethod
    def test_posts_event(api_call: ApiCall) -> None:
        job_id = uuid4()
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response()
        ) as request:
            post_job_completed(
                api_call,
                job_id=job_id,
                request_id=9,
                result=JobRequestResult.SUCCEEDED,
            )
        assert request.call_args.kwargs["url"].endswith("/events")
        assert request.call_args.kwargs["json"] == {
            "name": "JobCompleted",
            "jobId": str(job_id),
            "requestId": 9,
            "result": "succeeded",
        }
