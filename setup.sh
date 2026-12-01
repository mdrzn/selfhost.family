#!/usr/bin/env bash
# =============================================================================
# selfhost.family — first-run setup
#
# Run this once after `cp .env.example .env` and editing your DOMAIN +
# Hetzner Storage Box hostname. It will:
#   1. Sanity-check the host (docker, openssl, ssh-keygen present).
#   2. Generate strong passwords for any blank slots in .env.
#   3. Create the data + media directories with correct ownership.
#   4. Generate an SSH key for the backup container and prompt you to
#      add the public key to your Hetzner Storage Box.
#   5. Initialize the encrypted restic backup repository.
#   6. Pull all images and start the stack.
#   7. Print the URLs your family will use.
#
# Re-run safely — anything already done is skipped.
# =============================================================================

set -euo pipefail

# ---------- helpers ---------------------------------------------------------
bold()    { printf '\033[1m%s\033[0m\n' "$*"; }
green()   { printf '\033[32m%s\033[0m\n' "$*"; }
yellow()  { printf '\033[33m%s\033[0m\n' "$*"; }
red()     { printf '\033[31m%s\033[0m\n' "$*"; }
header()  { echo; bold "── $* ────────────────────────────────────────"; }

die() { red "ERROR: $*"; exit 1; }

# generates a URL-safe random string (no quotes / shell metachars)
genpw() { openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c "${1:-32}"; }

env_set() {
  local key="$1" value="$2"
  # If the key has a blank value (e.g. KEY=), replace with KEY=value.
  if grep -qE "^${key}=$" .env; then
    sed -i.bak "s|^${key}=$|${key}=${value}|" .env && rm -f .env.bak
    green "  • generated ${key}"
  fi
}

# ---------- 0. preflight ----------------------------------------------------
header "Preflight checks"
[ -f .env ] || die ".env not found. Run: cp .env.example .env && \$EDITOR .env"
command -v docker >/dev/null || die "docker not installed. See docs/01-fresh-install.md"
docker compose version >/dev/null 2>&1 || die "docker compose v2 not installed. See docs/01-fresh-install.md"
command -v openssl >/dev/null || die "openssl not installed (apt install openssl)"
command -v ssh-keygen >/dev/null || die "ssh-keygen not installed (apt install openssh-client)"

# Older .env files predate profiles: the manual setup always uses the domain + backup parts.
grep -q '^COMPOSE_PROFILES=' .env || printf '\nCOMPOSE_PROFILES=domain,backup\n' >> .env

# shellcheck disable=SC1091
set -a; source .env; set +a

[ "${DOMAIN:-family.example.com}" != "family.example.com" ] || die "Set DOMAIN in .env first (not the example value)."
[ -n "${ACME_EMAIL:-}" ]            || die "Set ACME_EMAIL in .env."
[ "${HETZNER_STORAGE_HOST:-uXXXXX.your-storagebox.de}" != "uXXXXX.your-storagebox.de" ] || die "Set HETZNER_STORAGE_HOST in .env (from your Storage Box dashboard)."
[ "${HETZNER_STORAGE_USER:-uXXXXX}" != "uXXXXX" ] || die "Set HETZNER_STORAGE_USER in .env."

green "✓ Host has Docker, openssl, ssh-keygen."
green "✓ .env has DOMAIN, ACME_EMAIL, and Hetzner Storage Box configured."

# ---------- 1. generate any missing passwords -------------------------------
header "Generating any missing passwords in .env"
env_set IMMICH_DB_PASSWORD          "$(genpw 32)"
env_set NEXTCLOUD_DB_PASSWORD       "$(genpw 32)"
env_set NEXTCLOUD_ADMIN_PASSWORD    "$(genpw 24)"
env_set VAULTWARDEN_ADMIN_TOKEN     "$(genpw 48)"
env_set RESTIC_PASSWORD             "$(genpw 48)"

# Re-source .env after generating
set -a; source .env; set +a

# ---------- 2. data directories ---------------------------------------------
header "Creating data directories"
mkdir -p \
  data/immich/{library,model-cache,postgres,redis} \
  data/vaultwarden \
  data/nextcloud/{html,db,redis} \
  data/jellyfin/{config,cache} \
  data/audiobookshelf/{config,metadata} \
  data/adguardhome/{work,conf} \
  data/uptime-kuma \
  data/diun \
  media audiobooks podcasts \
  caddy/{data,config} \
  backup/ssh
chmod 700 backup/ssh
green "✓ ./data/, ./media/, ./audiobooks/, ./podcasts/, ./caddy/, ./backup/ created."

# ---------- 3. SSH key for backup ------------------------------------------
header "SSH key for Hetzner Storage Box"
SSH_KEY="backup/ssh/id_ed25519"
if [ ! -f "$SSH_KEY" ]; then
  ssh-keygen -t ed25519 -N "" -C "family-stack-backup@${DOMAIN}" -f "$SSH_KEY" >/dev/null
  green "✓ Generated $SSH_KEY"
else
  green "✓ $SSH_KEY already exists, reusing."
fi

# Touch known_hosts and pre-trust the Storage Box (best-effort).
# The Storage Box serves SFTP on port 23; the backup container reads this config.
printf 'Host *.your-storagebox.de\n  Port 23\n  IdentityFile /root/.ssh/id_ed25519\n  IdentitiesOnly yes\n' > backup/ssh/config
chmod 600 backup/ssh/config

if [ ! -s backup/ssh/known_hosts ]; then
  if ssh-keyscan -p 23 -H "$HETZNER_STORAGE_HOST" >> backup/ssh/known_hosts 2>/dev/null; then
    green "✓ Recorded $HETZNER_STORAGE_HOST in known_hosts"
  else
    yellow "  • Couldn't auto-fetch host key for $HETZNER_STORAGE_HOST — will retry on first connection."
  fi
fi

echo
yellow "  ╭─────────────────────────────────────────────────────────────────────"
yellow "  │ ACTION REQUIRED — add this public key to your Hetzner Storage Box:"
yellow "  │"
sed 's/^/  │  /' "$SSH_KEY.pub"
yellow "  │"
yellow "  │ Steps:"
yellow "  │  1. Open https://robot.hetzner.com/storage"
yellow "  │  2. Click your Storage Box → Settings → 'Manage SSH keys' or"
yellow "  │     'SSH support' → enable, then add the key above."
yellow "  │  3. Verify access:"
yellow "  │       ssh -i $SSH_KEY -p 23 ${HETZNER_STORAGE_USER}@${HETZNER_STORAGE_HOST} ls"
yellow "  ╰─────────────────────────────────────────────────────────────────────"
echo
read -rp "Press ENTER once you've added the key to the Storage Box… "

# ---------- 4. initialize restic repo ---------------------------------------
header "Initializing encrypted backup repository"
# The backup image creates the repository on first contact if it is missing.
if docker compose run --rm backup snapshots >/dev/null 2>&1; then
  green "✓ Encrypted backup repository ready at sftp:${HETZNER_STORAGE_USER}@${HETZNER_STORAGE_HOST}:backups/family-stack"
  yellow "  ⚠  Save your RESTIC_PASSWORD somewhere safe. Without it you cannot restore."
else
  red "Could not reach the backup repository. Most common cause: the SSH key isn't on the Storage Box yet,"
  red "or SSH support is switched off in its settings. Re-run this script once that's fixed."
  exit 1
fi

# ---------- 5. pull + start -------------------------------------------------
header "Pulling images (this takes a few minutes the first time)"
docker compose pull

header "Starting the stack"
docker compose up -d

# ---------- 6. summary ------------------------------------------------------
sleep 3
header "All systems go"
cat <<EOF

  Your family cloud is live at:

    Dashboard         https://home.${DOMAIN}     (or just https://${DOMAIN})
    Photos            https://photos.${DOMAIN}
    Files / calendar  https://files.${DOMAIN}
    Passwords         https://passwords.${DOMAIN}
    Movies / TV       https://media.${DOMAIN}
    Audiobooks        https://books.${DOMAIN}
    DNS adblock       https://dns.${DOMAIN}      (set up on first visit)
    Status            https://status.${DOMAIN}

  Admin credentials (also stored in .env):
    Nextcloud         user: ${NEXTCLOUD_ADMIN_USER}    pass: ${NEXTCLOUD_ADMIN_PASSWORD}
    Vaultwarden admin token: ${VAULTWARDEN_ADMIN_TOKEN}
       (visit https://passwords.${DOMAIN}/admin)

  Next steps:
    • Caddy needs ~30s on first hit to provision Let's Encrypt certs.
    • Visit AdGuard Home setup wizard: http://<your-server-ip>:3001 once,
      then it'll move to https://dns.${DOMAIN}.
    • Set up Tailscale on the host: see docs/02-domain-dns.md.
    • Test a backup right now (instead of waiting for 03:00):
        docker compose exec backup backup

  Save .env somewhere safe — it contains your secrets.

EOF
