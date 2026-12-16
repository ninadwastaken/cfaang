"""Verify deployment databases without printing credentials."""
import os
import argparse
from pathlib import Path
import runpy
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deployment.environment import load_environment  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--sql-only', action='store_true',
                    help='Check SQL here; verify Mongo through web readiness.')
args = parser.parse_args()
load_environment()

import pymongo  # noqa: E402
from sqlalchemy import text  # noqa: E402

wsgi = os.environ.get(
    'PA_WSGI', f'/var/www/{os.environ["USER"]}_pythonanywhere_com_wsgi.py')
if not Path(wsgi).is_file():
    raise SystemExit('WSGI file not found; set PA_WSGI.')
application = runpy.run_path(wsgi)['application']
from sql_db import sql_db, ph  # noqa: E402
from sql_db.transactions import is_username_disabled  # noqa: E402
from argon2.exceptions import VerificationError  # noqa: E402
from data.db_connect import get_db  # noqa: E402

with application.app_context():
    sql_db.session.execute(text('SELECT 1'))
    # Connectivity alone does not confirm permission setup.
    from sql_db.models import Groups, Users  # noqa: E402
    dev = Users.query.filter_by(username='dev').first()
    if dev and not is_username_disabled(dev.username):
        try:
            insecure = ph.verify(dev.password, 'dev')
        except VerificationError:
            insecure = False
        if insecure:
            raise SystemExit(
                'Default development credentials are still enabled; '
                'resolve them before deploying.')
    if not Groups.query.filter_by(group_name='default').first():
        raise SystemExit('Initialize SQL permissions before deploying.')
if args.sql_only:
    print('Deployment preflight passed: SQL and permissions available.')
else:
    with pymongo.timeout(10):
        count = get_db().places.count_documents({})
    if count == 0:
        raise SystemExit('Place database is empty; stopped before reload.')
    print(f'Deployment preflight passed: SQL available; '
          f'{count} places available.')
