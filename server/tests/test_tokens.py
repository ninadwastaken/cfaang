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
        uuid=1,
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
        uuid=1,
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
        uuid=1,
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


@pytest.mark.parametrize("revoked,expires_delta,expected_status", [
    (None, timedelta(days=1), "active"),
    (None, timedelta(days=-1), "expired"),
    (datetime.now(timezone.utc), timedelta(days=1), "revoked"),
])
@patch("server.endpoints.get_api_token_data")
def test_get_token_status(
    mock_get_token, revoked, expires_delta, expected_status
):
    now = datetime.now(timezone.utc)

    mock_get_token.return_value = {
        "created_at": now,
        "expires_at": now + expires_delta,
        "revoked_at": revoked,
        "uid": 1
    }

    response = TEST_CLIENT.get(
        ep.TOKEN_EP,
        headers={"Authorization": f"Bearer {TOKEN}"}
    )

    assert response.status_code == HTTPStatus.OK
    assert response.get_json()["status"] == expected_status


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