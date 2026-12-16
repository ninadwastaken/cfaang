"""Load private deployment settings without logging values."""
import json
import os
from pathlib import Path


def load_environment():
    path = Path(os.environ.get(
        'MEETME_ENV_FILE', '~/.config/meetme/env.json')).expanduser()
    if path.exists():
        if path.stat().st_mode & 0o077:
            raise RuntimeError('Private environment file must have mode 600.')
        settings = json.loads(path.read_text())
        if not isinstance(settings, dict) or not all(
                isinstance(key, str) and isinstance(value, str)
                for key, value in settings.items()):
            raise RuntimeError(
                'Private environment file must contain string settings.')
        os.environ.update(settings)
    os.environ.setdefault('DISABLED_USERNAMES', 'dev')
    if not os.environ.get('MARIADB_URL'):
        raise RuntimeError(
            'Configure MARIADB_URL before deploying the security API.')
