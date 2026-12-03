# Note, this is mainly for authorization, authentication is still a work in progress!
from sql_db import sql_db
from sql_db.transactions import *

import hashlib
from datetime import datetime, timezone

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

# TODO: add ways to reduce lookups, maybe caching?
def is_permitted(endpoint_name: str, action: str, auth_header: str) -> bool:
    if not auth_header or action not in ACTION_MASKS:
        return False

    # first check if authenticated (i.e. has a valid api token)
    input_token = auth_header.removeprefix('Bearer ').strip()

    if not input_token:
        return False

    input_token_hash = hashlib.sha256(input_token.encode()).hexdigest()

    api_token_data = get_api_token_data(input_token_hash)

    if not api_token_data: # no matching token data found
        return False

    if api_token_data["revoked_at"] is not None: # found token is revoked
        return False

    if api_token_data["expires_at"] <= datetime.now(timezone.utc): # found token is expired
        return False

    # second check if authorized (i.e. api token's associated user has sufficient permissions to do the action on the endpoint)
    epid = get_endpoint_id(endpoint_name)

    if not epid:
        return False

    mask = get_user_permissions(api_token_data["uid"], epid)

    return bool(mask & ACTION_MASKS[action])
