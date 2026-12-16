from functools import wraps
from sqlalchemy import text

import os
import hashlib
import secrets

from datetime import datetime, timezone, timedelta

from server.extensions import cache

from sql_db import sql_db
from sql_db.models import *

# small check to see sql_db is reachable
def requires_db(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            sql_db.session.execute(text("SELECT 1"))
        except Exception as e:
            sql_db.session.rollback()
            print(f"MariaDB could not be reached: {e}")
            raise

        return fn(*args, **kwargs)

    return wrapper

def is_reachable():
    try:
        sql_db.session.execute(text("SELECT 1"))
    except Exception as e:
        sql_db.session.rollback()
        print(f"MariaDB could not be reached: {e}")
        raise

def is_username_disabled(username):
    disabled = {name.strip() for name in os.environ.get(
        'DISABLED_USERNAMES', '').split(',') if name.strip()}
    return isinstance(username, str) and username in disabled


def _user_is_disabled(uid):
    if not os.environ.get('DISABLED_USERNAMES', '').strip():
        return False
    user = Users.query.filter_by(uid=uid).first()
    return user is None or is_username_disabled(user.username)


# generic getters
def get_user_api_tokens(input_uid):
    return ApiTokens.query.filter_by(uid=input_uid).all()

def get_api_token_data(input_token):
    '''
        returning only the uid, created_at, revoked_at, and expires_at fields
    '''
    input_token_hash = hashlib.sha256(input_token.encode()).hexdigest()

    cache_key = f"api_token:{input_token_hash}"

    cached_token_data = cache.get(cache_key)

    if cached_token_data is not None:
        return None if _user_is_disabled(cached_token_data["uid"]) else cached_token_data

    found_api_token = ApiTokens.query.filter_by(token_hash=input_token_hash).first()

    if not found_api_token or _user_is_disabled(found_api_token.uid):
        return None

    token_data = {
        "uid": found_api_token.uid,
        "created_at": found_api_token.created_at,
        "revoked_at": found_api_token.revoked_at,
        "expires_at": found_api_token.expires_at
    }

    cache.set(cache_key, token_data, timeout=15)
    
    return token_data

def get_user(username):
    if is_username_disabled(username):
        return None
    found_user = Users.query.filter_by(username=username).first()
    if not found_user:
        return None
    return found_user

def get_endpoint_id(endpoint_name):
    cache_key = f"endpoint:{endpoint_name}"

    cached_epid = cache.get(cache_key)

    if cached_epid is not None:
        return cached_epid

    found_endpoint = Endpoints.query.filter_by(endpoint_name=endpoint_name).first()

    if not found_endpoint:
        return None

    # we can keep the endpoint cache longer since it's shared by everyone
    cache.set(cache_key, found_endpoint.epid, timeout=3600)

    return found_endpoint.epid

# generic setters
def set_api_token_revoked_at(input_token):
    """
        revokes an api token
        returns the date object of when revoked
    """
    
    input_token_hash = hashlib.sha256(input_token.encode()).hexdigest()

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    try:
        api_token = ApiTokens.query.filter_by(
            token_hash=input_token_hash
        ).first()

        if not api_token:
            return None

        api_token.revoked_at = now
        sql_db.session.commit()

    except Exception:
        sql_db.session.rollback()
        raise

    cache.delete(f"api_token:{input_token_hash}")

    return now

# retrieves user uid's permissions for endpoint epid
def get_user_permissions(uid, epid):
    cache_key = f"permissions:{uid}:{epid}"

    cached_mask = cache.get(cache_key)

    if cached_mask is not None:
        return cached_mask

    found_mask = sql_db.session.query(
        sql_db.func.coalesce(
            sql_db.func.bit_or(Permissions.mask), 0
        )
    ).join(
        GroupPermissions,
        Permissions.pmid == GroupPermissions.pmid
    ).join(
        GroupUsers,
        GroupPermissions.gid == GroupUsers.gid
    ).filter(
        GroupUsers.uid == uid,
        Permissions.epid == epid
    ).scalar()

    found_mask = int(found_mask or 0)

    cache.set(cache_key, found_mask, timeout=15)

    return found_mask

def create_new_user(username, password):
    # create the new user
    new_user = Users(username=username, password=password)

    sql_db.session.add(new_user)
    sql_db.session.flush()

    # add the new user to the default permissions group
    default = Groups.query.filter_by(group_name="default").first()

    if not default:
        return None
    
    default_new_user = GroupUsers(gid=default.gid, uid=new_user.uid)

    sql_db.session.add(default_new_user)
    sql_db.session.commit()

    return new_user

def create_new_api_token(input_uid, input_name):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    expires = now + timedelta(days=7)

    api_token = ApiTokens(uid=input_uid, name=input_name, token_hash=token_hash, created_at=now, expires_at=expires)

    if not api_token:
        return None

    sql_db.session.add(api_token)
    sql_db.session.commit()

    cache_key = f"api_token:{token_hash}"

    token_data = {
        "uid": input_uid,
        "name": input_name,
        "created_at": now,
        "revoked_at": None,
        "expires_at": expires
    }

    cache.set(cache_key, token_data, timeout=15)

    return {
        "token": token,
        "expires": expires
    }