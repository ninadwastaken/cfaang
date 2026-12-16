"""Fresh deployments seed permissions without creating default credentials."""
import os
os.environ.setdefault('MARIADB_URL', 'sqlite:///:memory:')

from flask import Flask
from sql_db import init_db, sql_db
from sql_db.models import Users, Groups, Permissions
from sql_db.seed import seed_database


def test_seed_has_no_default_admin_and_is_repeatable():
    app = Flask(__name__)
    previous = os.environ['MARIADB_URL']
    os.environ['MARIADB_URL'] = 'sqlite:///:memory:'
    try:
        init_db(app)
    finally:
        os.environ['MARIADB_URL'] = previous
    with app.app_context():
        sql_db.create_all()
        seed_database()
        seed_database()
        assert Users.query.count() == 0
        assert {row.group_name for row in Groups.query.all()} == {'admin', 'default'}
        assert Permissions.query.count() == 3
        sql_db.session.remove()
        sql_db.drop_all()
