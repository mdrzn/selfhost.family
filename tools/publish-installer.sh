#!/usr/bin/env bash
# Publishes the one-line installer on selfhost.family:
#   https://selfhost.family/install        <- setup/cloud-init.yaml
#   https://selfhost.family/bundle.tar.gz  <- this repository, without data or secrets
# The Hetzner "Cloud config" line is:   #include https://selfhost.family/install
set -euo pipefail
cd "$(dirname "$0")/.."
DOCROOT="${DOCROOT:-$HOME/public_html}"

tar --exclude-vcs \
    --exclude='./data' --exclude='./.env' --exclude='./.env.bak' \
    --exclude='./backup/ssh' --exclude='./caddy/data' --exclude='./caddy/config' \
    --exclude='./media' --exclude='./audiobooks' --exclude='./podcasts' \
    --exclude='./setup/state.json' --exclude='./setup/claim-open' \
    --exclude='*.pyc' --exclude='__pycache__' \
    --transform 's,^\.,family-stack,' \
    -czf "$DOCROOT/bundle.tar.gz.tmp" .
mv "$DOCROOT/bundle.tar.gz.tmp" "$DOCROOT/bundle.tar.gz"
cp setup/cloud-init.yaml "$DOCROOT/install"
chmod 644 "$DOCROOT/bundle.tar.gz" "$DOCROOT/install"

echo "published:"
ls -la "$DOCROOT/install" "$DOCROOT/bundle.tar.gz"
sha256sum "$DOCROOT/bundle.tar.gz"
