#!/usr/bin/env bash
# =============================================================================
# selfhost.family — first-boot bootstrap (run once by cloud-init as root)
#
#   * firewall: only SSH and the setup page are open to the internet;
#     traffic from the family's Tailscale devices is allowed
#   * starts the browser setup (setup/wizard.py) on 127.0.0.1:8088
#   * puts it behind Caddy on https://<public IP> with a Let's Encrypt
#     IP-address certificate (6-day "shortlived" profile), so passwords
#     typed into the setup page travel encrypted even without a domain
# The setup page closes its public door itself when setup is finished.
# =============================================================================
set -euo pipefail

STACK=/opt/family-stack
cd "$STACK"

# Public IPv4: Hetzner's metadata service first, a public echo service as fallback.
IP="$(curl -fsS --max-time 5 http://169.254.169.254/hetzner/v1/metadata/public-ipv4 || true)"
[ -n "$IP" ] || IP="$(curl -fsS --max-time 10 https://api.ipify.org)"

mkdir -p /etc/selfhost-family
chmod 700 /etc/selfhost-family
printf 'PUBLIC_IP=%s\n' "$IP" > /etc/selfhost-family/setup.env

# Anyone who reaches the setup page in the first 3 hours can claim the server.
# To reopen the window later (over SSH):  touch /opt/family-stack/setup/claim-open
date +%s > "$STACK/setup/claim-open"

# Firewall
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment 'ssh'
ufw allow 80/tcp comment 'family-setup (closed after setup)'
ufw allow 443/tcp comment 'family-setup (closed after setup)'
ufw allow in on tailscale0 comment 'family devices'
ufw --force enable

systemctl enable --now tailscaled

# The setup page
install -m 644 "$STACK/setup/family-setup.service" /etc/systemd/system/family-setup.service
systemctl daemon-reload
systemctl enable --now family-setup.service

# HTTPS in front of it
docker rm -f family-setup-proxy >/dev/null 2>&1 || true
docker run -d --name family-setup-proxy --restart unless-stopped --network host \
  -e PUBLIC_IP="$IP" \
  -v "$STACK/setup/Caddyfile.setup:/etc/caddy/Caddyfile:ro" \
  -v family-setup-caddy:/data \
  caddy:2.10-alpine

echo "selfhost.family: setup page starting at https://$IP"
