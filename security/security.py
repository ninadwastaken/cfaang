# Note, this is mainly for authorization, authentication is still a work in progress!
from sql_db import sql_db
from sql_db.transactions import *

import hashlib
from datetime import datetime, timezone

import logging

# Actions
CREATE = 'CREATE'
READ = 'READ'
UPDATE = 'UPDATE'
DELETE = 'DELETE'

# Action masks
ACTION_MASKS = {
    CREATE: 0b1000,
    READ: 0b0100,
    UPDATE: 0b0010,
    DELETE: 0b0001,
}

# Endpoints
PLACES = 'places'
MEET = 'meet'
ENDPOINTS = 'endpoints'

# loggin setup
logger = logging.getLogger("security")
logger.setLevel(logging.INFO)

handler = logging.FileHandler("security.log")
handler.setFormatter(
    logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s"
    )
)

logger.addHandler(handler)

def log_security_event(event, endpoint_name, action, uid=None, reason=None):
    logger.info(
        "event=%s uid=%s endpoint=%s action=%s reason=%s",
        event,
        uid,
        endpoint_name,
        action,
        reason
    )

def is_permitted(endpoint_name: str, action: str, auth_header: str) -> bool:
    if not auth_header or action not in ACTION_MASKS:
        return False

    # first check if authenticated (i.e. has a valid api token)
    input_token = auth_header.removeprefix('Bearer ').strip()

    if not input_token:
        return False

    api_token_data = get_api_token_data(input_token)

    if not api_token_data: # no matching token data found
        print('A')
        log_security_event(
            event="authentication_failed",
            endpoint_name=endpoint_name,
            action=action,
            reason="invalid_token"
        )
        return False

    if api_token_data["revoked_at"] is not None: # found token is revoked
        print('B')
        log_security_event(
            event="authentication_failed",
            endpoint_name=endpoint_name,
            action=action,
            reason="invalid_token"
        )
        return False

    if api_token_data["expires_at"].replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc): # found token is expired
        print('C')
        log_security_event(
            event="authentication_failed",
            endpoint_name=endpoint_name,
            action=action,
            reason="invalid_token"
        )
        return False

    # second check if authorized (i.e. api token's associated user has sufficient permissions to do the action on the endpoint)
    epid = get_endpoint_id(endpoint_name)

    if not epid:
        log_security_event(
            event="endpoint_not_found",
            endpoint_name=endpoint_name,
            action=action,
            uid=api_token_data["uid"],
            reason="unknown_endpoint"
        )
        return False

    mask = get_user_permissions(api_token_data["uid"], epid)

    permitted = bool(mask & ACTION_MASKS[action])

    if not permitted:
        log_security_event(
            event="authorization_denied",
            endpoint_name=endpoint_name,
            action=action,
            uid=api_token_data["uid"],
            reason="insufficient_permissions"
        )
    else:
        log_security_event(
            event="authorization_granted",
            endpoint_name=endpoint_name,
            action=action,
            uid=api_token_data["uid"]
        )

    return permitted

