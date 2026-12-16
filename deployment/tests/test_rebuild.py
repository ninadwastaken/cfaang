"""Deployment checks web readiness and restores code after reload failures."""
import os
from pathlib import Path
import subprocess

import pytest


@pytest.mark.parametrize('fail_readiness', [False, True])
def test_reload_and_rollback(tmp_path, fail_readiness):
    root = Path(__file__).resolve().parents[2]
    commands = tmp_path / 'bin'
    commands.mkdir()
    log = tmp_path / 'commands.log'
    stub = '''#!/bin/bash
name=${0##*/}
printf '%s %s\\n' "$name" "$*" >> "$COMMAND_LOG"
case "$name" in
  git)
    if [[ "$1" == rev-parse ]]; then echo previous-commit; fi ;;
  curl)
    if [[ "$FAIL_READINESS" == 1 && -f "$RELOAD_MARKER" ]]; then exit 22; fi ;;
  touch) /usr/bin/touch "$RELOAD_MARKER" ;;
esac
'''
    for command in ['git', 'python', 'curl', 'touch', 'sleep']:
        path = commands / command
        path.write_text(stub)
        path.chmod(0o700)
    env = dict(os.environ, PATH=f'{commands}:{os.environ["PATH"]}',
               PA_PROJECT_DIR=str(tmp_path),
               PA_PYTHON=str(commands / 'python'),
               COMMAND_LOG=str(log), RELOAD_MARKER=str(tmp_path / 'reload'),
               FAIL_READINESS='1' if fail_readiness else '0')
    result = subprocess.run(['bash', str(root / 'deployment/rebuild.sh'),
                             'a' * 40], env=env, capture_output=True)
    records = log.read_text()
    assert 'python deployment/check_deployment.py --sql-only' in records
    assert records.count('/ready') >= 1
    if fail_readiness:
        assert result.returncode != 0
        assert 'git checkout --detach previous-commit' in records
        assert records.count('touch ') == 2
    else:
        assert result.returncode == 0, result.stderr
        assert '/health' in records
        assert records.count('/ready') == 2
