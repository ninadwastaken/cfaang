#!/usr/bin/env bash
# Runs on PythonAnywhere. Private environment is configured before this command.
set -euo pipefail
commit="${1:?Supply the tested commit SHA}"
[[ "$commit" =~ ^[a-f0-9]{40}$ ]] || exit 2
cd "${PA_PROJECT_DIR:-$HOME/cfaang}"
if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo 'Tracked deployment files have local changes. Resolve them before deploying.' >&2
  exit 1
fi
git fetch origin master
git merge-base --is-ancestor "$commit" origin/master
previous="$(git rev-parse HEAD)"
wsgi="${PA_WSGI:-/var/www/$(whoami)_pythonanywhere_com_wsgi.py}"
reloaded=false
rollback() {
  result=$?
  if [[ "$result" -ne 0 ]]; then
    git checkout --detach "$previous"
    if [[ "$reloaded" == true ]]; then
      touch "$wsgi"
    fi
    echo 'Deployment failed; previous code restored.' >&2
  fi
  exit "$result"
}
trap rollback EXIT
git checkout --detach "$commit"
python_bin="${PA_PYTHON:-$HOME/.virtualenvs/meetme-security/bin/python}"
"$python_bin" -m pip install -r requirements.txt
# No schema creation, account creation, seeding, or data import on routine deploys.
# SSH hosts have rotating outbound IPs. Mongo must be checked from the web
# worker, whose address is allowlisted in Atlas, rather than the SSH host.
"$python_bin" deployment/check_deployment.py --sql-only
base_url="https://$(whoami).pythonanywhere.com"
curl --fail --silent --show-error --max-time 30 "$base_url/ready"
touch "$wsgi"
reloaded=true
sleep 5
curl --fail --silent --show-error --max-time 30 --retry 5 \
  --retry-all-errors --retry-delay 5 "$base_url/health"
curl --fail --silent --show-error --max-time 30 --retry 5 \
  --retry-all-errors --retry-delay 5 "$base_url/ready"
echo "Reload requested for $commit. Previous commit: $previous"
