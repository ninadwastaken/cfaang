"""Private settings must not leak or silently accept unsafe files."""
import json
import pytest
from deployment.environment import load_environment


def test_loads_private_sql_setting(tmp_path, monkeypatch):
    path = tmp_path / 'env.json'
    path.write_text(json.dumps({'MARIADB_URL': 'sqlite:///:memory:'}))
    path.chmod(0o600)
    monkeypatch.setenv('MEETME_ENV_FILE', str(path))
    monkeypatch.delenv('MARIADB_URL', raising=False)
    load_environment()
    import os
    assert os.environ['MARIADB_URL'] == 'sqlite:///:memory:'


def test_rejects_world_readable_settings(tmp_path, monkeypatch):
    path = tmp_path / 'env.json'
    path.write_text('{"MARIADB_URL":"private-value"}')
    path.chmod(0o644)
    monkeypatch.setenv('MEETME_ENV_FILE', str(path))
    with pytest.raises(RuntimeError, match='mode 600'):
        load_environment()


def test_missing_sql_setting_has_actionable_error(tmp_path, monkeypatch):
    monkeypatch.setenv('MEETME_ENV_FILE', str(tmp_path / 'missing'))
    monkeypatch.delenv('MARIADB_URL', raising=False)
    with pytest.raises(RuntimeError, match='Configure MARIADB_URL'):
        load_environment()
