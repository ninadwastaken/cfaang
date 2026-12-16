from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import server.endpoints as ep

ep.app.config["RATELIMIT_ENABLED"] = False
ep.limiter.enabled = False

from argon2 import PasswordHasher

from http import HTTPStatus
from argon2.exceptions import VerificationError

TEST_CLIENT = ep.app.test_client()

TOKEN = "test-secret-token"

password_hasher = PasswordHasher()
TEST_PASSWORD = "test-password"
TEST_PASSWORD_HASH = password_hasher.hash(TEST_PASSWORD)

# -------------------------
# POST /token
# -------------------------

@patch("server.endpoints.create_new_api_token")
@patch("server.endpoints.get_user")
def test_create_token_success(mock_get_user, mock_create_token):
    expires = datetime.now(timezone.utc) + timedelta(days=7)

    mock_get_user.return_value = SimpleNamespace(
        uid=1,
        password=TEST_PASSWORD_HASH
    )

    mock_create_token.return_value = {
        "token": TOKEN,
        "expires": expires
    }

    response = TEST_CLIENT.post(
        ep.TOKEN_EP,
        json={"username": "testuser", "password": TEST_PASSWORD}
    )

    assert response.status_code == HTTPStatus.CREATED
    assert response.get_json()["access_token"] == TOKEN
    assert response.get_json()["token_type"] == "Bearer"


def test_create_token_missing_credentials():
    response = TEST_CLIENT.post(ep.TOKEN_EP, json={})

    assert response.status_code == HTTPStatus.BAD_REQUEST


def test_create_token_missing_json():
    response = TEST_CLIENT.post(ep.TOKEN_EP)

    assert response.status_code == HTTPStatus.BAD_REQUEST


@patch("server.endpoints.get_user", return_value=None)
def test_create_token_unknown_user(mock_get_user):
    response = TEST_CLIENT.post(
        ep.TOKEN_EP,
        json={"username": "unknown", "password": "password"}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.get_json()["message"] == "Invalid credentials."


@patch("server.endpoints.get_user")
def test_create_token_wrong_password(mock_get_user):
    mock_get_user.return_value = SimpleNamespace(
        uid=1,
        password=TEST_PASSWORD_HASH
    )

    response = TEST_CLIENT.post(
        ep.TOKEN_EP,
        json={"username": "testuser", "password": "wrong-password"}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED


@patch("server.endpoints.create_new_api_token", return_value=None)
@patch("server.endpoints.get_user")
def test_create_token_database_failure(mock_get_user, mock_create_token):
    mock_get_user.return_value = SimpleNamespace(
        uid=1,
        password=TEST_PASSWORD_HASH
    )

    response = TEST_CLIENT.post(
        ep.TOKEN_EP,
        json={"username": "alice", "password": TEST_PASSWORD}
    )

    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


# -------------------------
# GET /token
# -------------------------

def test_get_token_without_authorization_header():
    response = TEST_CLIENT.get(ep.TOKEN_EP)

    assert response.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.parametrize("header", [
    "Basic abc123",
    "Bearer ",
    "abc123",
])
def test_get_token_invalid_authorization_header(header):
    response = TEST_CLIENT.get(
        ep.TOKEN_EP,
        headers={"Authorization": header}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED


@patch("server.endpoints.get_api_token_data", return_value=None)
def test_get_unknown_token(mock_get_token):
    response = TEST_CLIENT.get(
        ep.TOKEN_EP,
        headers={"Authorization": f"Bearer {TOKEN}"}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED


def make_token(tid, name, expires_delta, revoked_at=None):
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        tid=tid,
        name=name,
        created_at=now,
        expires_at=now + expires_delta,
        revoked_at=revoked_at,
    )


@patch("server.endpoints.get_user_api_tokens")
@patch("server.endpoints.get_api_token_data")
def test_get_token_lists_statuses(mock_get_token, mock_get_tokens):
    now = datetime.now(timezone.utc)

    # The caller's own token must be active to get past the auth check.
    mock_get_token.return_value = {
        "uid": 1,
        "revoked_at": None,
        "expires_at": now + timedelta(days=1),
    }
    mock_get_tokens.return_value = [
        make_token(1, "active", timedelta(days=1)),
        make_token(2, "expired", timedelta(days=-1)),
        make_token(3, "revoked", timedelta(days=1), revoked_at=now),
    ]

    response = TEST_CLIENT.get(
        ep.TOKEN_EP,
        headers={"Authorization": f"Bearer {TOKEN}"}
    )

    assert response.status_code == HTTPStatus.OK
    statuses = {t["name"]: t["status"]
                for t in response.get_json()["tokens"]}
    assert statuses == {
        "active": "active",
        "expired": "expired",
        "revoked": "revoked",
    }
    mock_get_tokens.assert_called_once_with(1)


@pytest.mark.parametrize("revoked,expires_delta,message", [
    (datetime.now(timezone.utc), timedelta(days=1), "Token revoked."),
    (None, timedelta(days=-1), "Token expired."),
])
@patch("server.endpoints.get_user_api_tokens")
@patch("server.endpoints.get_api_token_data")
def test_get_token_rejects_inactive_caller(
    mock_get_token, mock_get_tokens, revoked, expires_delta, message
):
    now = datetime.now(timezone.utc)
    mock_get_token.return_value = {
        "uid": 1,
        "revoked_at": revoked,
        "expires_at": now + expires_delta,
    }

    response = TEST_CLIENT.get(
        ep.TOKEN_EP,
        headers={"Authorization": f"Bearer {TOKEN}"}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.get_json()["message"] == message
    mock_get_tokens.assert_not_called()


# -------------------------
# DELETE /token
# -------------------------

@patch("server.endpoints.get_api_token_data", return_value=None)
def test_revoke_unknown_token(mock_get_token):
    response = TEST_CLIENT.delete(
        ep.TOKEN_EP,
        headers={"Authorization": f"Bearer {TOKEN}"}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED


@patch("server.endpoints.set_api_token_revoked_at")
@patch("server.endpoints.get_api_token_data")
def test_revoke_token_success(mock_get_token, mock_revoke):
    now = datetime.now(timezone.utc)

    mock_get_token.return_value = {
        "uid": 1,
        "revoked_at": None
    }
    mock_revoke.return_value = now

    response = TEST_CLIENT.delete(
        ep.TOKEN_EP,
        headers={"Authorization": f"Bearer {TOKEN}"}
    )

    assert response.status_code == HTTPStatus.OK
    assert response.get_json()["message"] == "Token revoked successfully."
    mock_revoke.assert_called_once_with(TOKEN)


@patch("server.endpoints.set_api_token_revoked_at")
@patch("server.endpoints.get_api_token_data")
def test_revoke_already_revoked_token(mock_get_token, mock_revoke):
    mock_get_token.return_value = {
        "uid": 1,
        "revoked_at": datetime.now(timezone.utc)
    }

    response = TEST_CLIENT.delete(
        ep.TOKEN_EP,
        headers={"Authorization": f"Bearer {TOKEN}"}
    )

    assert response.status_code == HTTPStatus.OK
    assert response.get_json()["message"] == "Token already revoked."
    mock_revoke.assert_not_called()