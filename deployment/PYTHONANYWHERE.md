# PythonAnywhere deployment

The deployed API needs both MongoDB Atlas (places) and MySQL/MariaDB (accounts,
permissions, token hashes). Keep the existing Atlas URI and populated database.
`CLOUD_MONGO=1` now honors `MONGO_URI` before the legacy class database fallback.

## Private settings

Store settings in `/home/ninad1305/.config/meetme/env.json` with mode 600; never
commit this file. Its `MARIADB_URL` value is a SQLAlchemy connection URL, normally
`mysql+pymysql://USER:ENCODED_PASSWORD@HOST/DATABASE`. Obtain the actual host,
database and credentials from the database owner; `mariadb` is only a Docker
service name and cannot be used as the PythonAnywhere database host.

Before `from server.endpoints import app as application`, the private WSGI file
must insert `/home/ninad1305/cfaang` in `sys.path`, then run:

```python
from deployment.environment import load_environment
load_environment()
```

Deployment settings disable username `dev` by default through
`DISABLED_USERNAMES=dev`. Both new logins and existing cached tokens for that
account are denied, without deleting shared SQL records. Only override this
setting after removing development credentials.

Keep the existing MongoDB environment configuration in the private JSON file. Never
print the URI, passwords, or deployment keys. SQL connections use pre-ping and a
280-second recycle interval for PythonAnywhere's idle connection timeout.

## First deployment

1. Install `requirements.txt` in the `meetme-security` Python 3.13 virtualenv,
   and select that virtualenv in the PythonAnywhere Web configuration.
2. Configure private SQL settings and WSGI as above.
3. Run `python deployment/bootstrap_sql.py` explicitly on the deployment host.
   This creates missing tables and default/admin permission groups, but **no
   users or passwords**. Do not import the old SQL dump containing development
   accounts. Review migrations for later changes to existing table definitions.
4. Run `python deployment/check_deployment.py`. It checks SQL permissions and a
   nonempty MongoDB places collection without printing credentials.
5. Reload the PythonAnywhere web app. Verify `/health` and `/ready`, register a
   normal user, obtain a token via `/token`, and use that token for `/meet`.
   Requests without authorization must return 403; normal users cannot access
   `/endpoints`. Verify revocation prevents further use of the token.

Registration uses 3–32 character usernames and 12–128 character passwords.
Public health/readiness do not require sign-in; `/ready` checks MongoDB only.
Do not embed a shared token in `EXPO_PUBLIC_*` variables. The mobile app keeps
per-user tokens in memory only and drops the session on expiry or 401/403.

## Optional automatic deployments

The workflow deploys master **only after both Python and mobile jobs pass**.
It remains disabled until repository variable `PA_DEPLOY_ENABLED=true` is set.
In GitHub environment `pa_deploy`, configure `PA_SSH_PRIVATE_KEY` and
`PA_SSH_KNOWN_HOSTS` (verified host key for `ssh.pythonanywhere.com`). Provision
the matching authorized SSH public key on PythonAnywhere. Never disable host
verification. Configure environment approvals if desired.

Install the updated scripts on PythonAnywhere once before enabling automation.
The remote script fetches master, verifies the supplied tested commit belongs to
master, checks for tracked local changes, installs dependencies, performs the
SQL preflight, checks web readiness, then touches the WSGI file to request reload
and checks health/readiness again. SSH hosts have rotating outbound IPs, so
MongoDB connectivity is checked through the allowlisted web worker. It never seeds SQL or
imports/replaces MongoDB during routine deployment. A failure before reload
restores the previous checkout and reloads it if needed; dependency installation is not transactional.
Keep the previous commit and virtualenv backup for operational rollback.
