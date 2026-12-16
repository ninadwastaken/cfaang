"""Deployment account denylist applies even to already cached bearer tokens."""
import hashlib
from datetime import datetime, timedelta, timezone
from flask import Flask
import pytest
from sql_db import init_db, sql_db
from sql_db.models import Users, ApiTokens
from sql_db import transactions
from server.extensions import cache


@pytest.fixture
def database(monkeypatch):
    monkeypatch.setenv('MARIADB_URL', 'sqlite:///:memory:')
    app = Flask(__name__)
    app.config['CACHE_TYPE'] = 'SimpleCache'
    init_db(app)
    cache.init_app(app)
    with app.app_context():
        sql_db.create_all()
        sql_db.session.add(Users(uid=1, username='dev', password='unused'))
        sql_db.session.add(Users(uid=2, username='normal', password='unused'))
        sql_db.session.add(ApiTokens(
            uid=1, token_hash=hashlib.sha256(b'existing-token').hexdigest(),
            expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        sql_db.session.commit()
        cache.clear()
        yield
        sql_db.session.remove()
        sql_db.drop_all()
        cache.clear()


def test_disabled_user_cannot_log_in_but_normal_user_can(database, monkeypatch):
    monkeypatch.setenv('DISABLED_USERNAMES', 'dev')
    assert transactions.get_user('dev') is None
    assert transactions.get_user('normal').uid == 2
    assert Users.query.filter_by(username='dev').count() == 1


def test_disabling_user_invalidates_cached_and_uncached_tokens(database, monkeypatch):
    monkeypatch.setenv('DISABLED_USERNAMES', '')
    assert transactions.get_api_token_data('existing-token')['uid'] == 1
    monkeypatch.setenv('DISABLED_USERNAMES', 'dev')
    assert transactions.get_api_token_data('existing-token') is None
    cache.clear()
    assert transactions.get_api_token_data('existing-token') is None
    assert ApiTokens.query.count() == 1
