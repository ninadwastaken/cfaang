import click

from sql_db import sql_db, ph
from sql_db.models import *

def seed_users():
    # create dev user
    if not Users.query.filter_by(username="dev").first():
        # WARNING, THE PASSWORD IS JUST 'dev', DO NOT USE THIS IN PROD!!!
        dev = Users(username="dev", password=ph.hash("dev"))
        sql_db.session.add(dev)

def seed_groups():
    # create normal user group
    if not Groups.query.filter_by(group_name="default").first():
        default = Groups(group_name="default")
        sql_db.session.add(default)

    # create admin group
    if not Groups.query.filter_by(group_name="admin").first():
        admin = Groups(group_name="admin")
        sql_db.session.add(admin)

READ = 0b0100  # must match sec.READ in security/security.py

# endpoints that call sec.is_permitted
PROTECTED_ENDPOINTS = ["endpoints", "places", "meet"]

# permission_name -> endpoint_name
PERMISSIONS = {
    "endpoints-read": "endpoints",
    "places-read": "places",
    "meet-read": "meet",
}

# group_name -> permissions it gets
GROUP_PERMISSIONS = {
    "default": ["places-read", "meet-read"],                    # everything except /endpoints
    "admin": ["endpoints-read", "places-read", "meet-read"],    # everything
}

def seed_endpoints():
    for name in PROTECTED_ENDPOINTS:
        if not Endpoints.query.filter_by(endpoint_name=name).first():
            sql_db.session.add(Endpoints(endpoint_name=name))

def seed_permissions():
    for perm_name, ep_name in PERMISSIONS.items():
        endpoint = Endpoints.query.filter_by(endpoint_name=ep_name).first()
        if not endpoint:
            raise Exception(f"Endpoint '/{ep_name}' does not exist.")

        if not Permissions.query.filter_by(permission_name=perm_name).first():
            sql_db.session.add(Permissions(
                epid=endpoint.epid,
                permission_name=perm_name,
                mask=READ
            ))

def seed_group_users():
    # dev belongs to both default and admin
    dev = Users.query.filter_by(username="dev").first()
    if not dev:
        raise Exception("Could not find dev user")

    for group_name in ("default", "admin"):
        group = Groups.query.filter_by(group_name=group_name).first()
        if not group:
            raise Exception(f"Could not find {group_name} group")

        if not GroupUsers.query.filter_by(gid=group.gid, uid=dev.uid).first():
            sql_db.session.add(GroupUsers(gid=group.gid, uid=dev.uid))

def seed_group_permissions():
    for group_name, perm_names in GROUP_PERMISSIONS.items():
        group = Groups.query.filter_by(group_name=group_name).first()
        if not group:
            raise Exception(f"Could not find {group_name} group")

        for perm_name in perm_names:
            perm = Permissions.query.filter_by(permission_name=perm_name).first()
            if not perm:
                raise Exception(f"Could not find {perm_name} permission")

            if not GroupPermissions.query.filter_by(gid=group.gid, pmid=perm.pmid).first():
                sql_db.session.add(GroupPermissions(gid=group.gid, pmid=perm.pmid))


def seed_database():
    try:
        seed_users()
        seed_groups()
        seed_endpoints()
        seed_permissions()
        seed_group_users()
        seed_group_permissions()

        sql_db.session.commit()
    except Exception as e:
        print(f"seeding database failed: {e}")
        sql_db.session.rollback()
        raise


@click.command("seed")
def seed_command():
    seed_database()
    click.echo("Seeding database finished.")