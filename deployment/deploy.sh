#!/usr/bin/env bash
# Run after CI passes. Uses SSH keys and verified host keys, never account passwords.
set -euo pipefail
: "${PA_USER:?Set PA_USER}"
: "${PA_COMMIT:?Set PA_COMMIT to the tested commit SHA}"
PA_HOST="${PA_HOST:-ssh.pythonanywhere.com}"
[[ "$PA_USER" =~ ^[a-zA-Z0-9_-]+$ ]] || exit 2
[[ "$PA_COMMIT" =~ ^[a-f0-9]{40}$ ]] || exit 2
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes "$PA_USER@$PA_HOST" \
  "bash /home/$PA_USER/cfaang/deployment/rebuild.sh '$PA_COMMIT'"
