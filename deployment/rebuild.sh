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
rollback() {
  result=$?
  if [[ "$result" -ne 0 ]]; then
    git checkout --detach "$previous"
    echo 'Deployment failed before reload; previous code restored.' >&2
  fi
  exit "$result"
}
trap rollback EXIT
git checkout --detach "$commit"
python_bin="${PA_PYTHON:-$HOME/.virtualenvs/meetme-security/bin/python}"
"$python_bin" -m pip install -r requirements.txt
# No schema creation, account creation, seeding, or data import on routine deploys.
"$python_bin" deployment/check_deployment.py
wsgi="${PA_WSGI:-/var/www/$(whoami)_pythonanywhere_com_wsgi.py}"
touch "$wsgi"
echo "Reload requested for $commit. Previous commit: $previous"
