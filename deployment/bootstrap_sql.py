"""Explicit first-time SQL setup. Does not import places or create users."""
import os
from pathlib import Path
import runpy
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deployment.environment import load_environment  # noqa: E402

load_environment()
wsgi = os.environ.get(
    'PA_WSGI', f'/var/www/{os.environ["USER"]}_pythonanywhere_com_wsgi.py')
app = runpy.run_path(wsgi)['application']
from sql_db import sql_db  # noqa: E402
from sql_db.seed import seed_database  # noqa: E402

with app.app_context():
    # Fresh database setup; later schema changes need migrations.
    sql_db.create_all()
    seed_database()
print('SQL tables and permissions initialized. No default users created.')
