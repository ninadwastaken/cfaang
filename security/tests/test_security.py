import security.security as sec

from datetime import datetime, timezone, timedelta
from unittest.mock import patch

def setup_valid_mocks(mock_token, mock_endpoint, mock_permissions):
    mock_token.return_value = {
        "uid": 1,
        "revoked_at": None,
        "expires_at": datetime.now(timezone.utc) + timedelta(days=7)
    }

    mock_endpoint.return_value = 1
    mock_permissions.return_value = sec.ACTION_MASKS["READ"]


@patch("security.security.get_user_permissions")
@patch("security.security.get_endpoint_id")
@patch("security.security.get_api_token_data")
def test_authorization_granted(mock_token, mock_endpoint, mock_permissions, caplog):
    setup_valid_mocks(mock_token, mock_endpoint, mock_permissions)

    with caplog.at_level("INFO", logger="security"):
        result = sec.is_permitted("places", "READ", "Bearer fake_token")

    assert result is True
    assert "authorization_granted" in caplog.text


@patch("security.security.get_user_permissions")
@patch("security.security.get_endpoint_id")
@patch("security.security.get_api_token_data")
def test_authorization_denied(mock_token, mock_endpoint, mock_permissions, caplog):
    setup_valid_mocks(mock_token, mock_endpoint, mock_permissions)

    with caplog.at_level("INFO", logger="security"):
        result = sec.is_permitted("places", "DELETE", "Bearer fake_token")

    assert result is False
    assert "authorization_denied" in caplog.text
    assert "insufficient_permissions" in caplog.text


@patch("security.security.get_api_token_data")
def test_invalid_token(mock_token, caplog):
    mock_token.return_value = None

    with caplog.at_level("INFO", logger="security"):
        result = sec.is_permitted("places", "READ", "Bearer invalid_token")

    assert result is False
    assert "authentication_failed" in caplog.text


@patch("security.security.get_endpoint_id")
@patch("security.security.get_api_token_data")
def test_unknown_endpoint(mock_token, mock_endpoint, caplog):
    mock_token.return_value = {
        "uid": 1,
        "revoked_at": None,
        "expires_at": datetime.now(timezone.utc) + timedelta(days=7)
    }

    mock_endpoint.return_value = None

    with caplog.at_level("INFO", logger="security"):
        result = sec.is_permitted("unknown", "READ", "Bearer fake_token")

    assert result is False
    assert "endpoint_not_found" in caplog.text
