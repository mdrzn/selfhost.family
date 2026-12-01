#!/usr/bin/env python3
"""
selfhost.family — browser setup.

Runs as root on the family server, on 127.0.0.1:8088. bootstrap.sh puts it
behind Caddy on https://<public IP> until setup is finished; afterwards it is
reachable only from the family's Tailscale devices (https://<server>:9443).

Steps:  claim the server -> backup space -> Tailscale -> install -> done.

Python standard library only. FAMILY_SETUP_DRYRUN=1 simulates every system
command so the flow can be tried on any machine.
"""

import hashlib
import hmac
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STACK = os.environ.get("FAMILY_STACK", "/opt/family-stack")
STATE_FILE = os.path.join(STACK, "setup", "state.json")
CLAIM_FILE = os.path.join(STACK, "setup", "claim-open")
LISTEN = ("127.0.0.1", int(os.environ.get("FAMILY_SETUP_PORT", "8088")))
DRY = os.environ.get("FAMILY_SETUP_DRYRUN") == "1"
CLAIM_WINDOW = 3 * 3600  # seconds after bootstrap during which the server can be claimed

# Each app is published by `tailscale serve` on its own HTTPS port of the server's tailnet name.
APPS = [
    # key,        label,              tailnet port, local port, what to tell the family
    ("photos",    "Photos (Immich)",            443,  2283, "Install the Immich app and use this address as the server."),
    ("files",     "Files (Nextcloud)",          8443, 8083, "Install the Nextcloud app, or open it in the browser."),
    ("passwords", "Passwords (Vaultwarden)",    8444, 8081, "Use a Bitwarden app; set this address as a self-hosted server."),
    ("media",     "Movies (Jellyfin)",          8445, 8096, "Install the Jellyfin app on the TV and phones."),
    ("books",     "Audiobooks (Audiobookshelf)", 8446, 13378, "Install the Audiobookshelf app."),
    ("dns",       "Ad blocking (AdGuard Home)", 8447, 8084, "Admin page for the filters."),
    ("home",      "Dashboard (Homepage)",       8448, 3000, "One page with every app."),
    ("status",    "Status (Uptime Kuma)",       8449, 3002, "Create its admin account on first visit."),
]
PANEL_PORT = 9443  # this setup page, on the tailnet, after setup

SSH_CONFIG = "Host *.your-storagebox.de\n  Port 23\n  IdentityFile /root/.ssh/id_ed25519\n  IdentitiesOnly yes\n"

lock = threading.RLock()
memory = {"password": None}  # the family password lives only in memory
ts_proc = {"url": None, "error": None, "started": False}


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, STATE_FILE)


def update_state(**changes):
    with lock:
        s = load_state()
        s.update(changes)
        save_state(s)
        return s


def claim_window_open():
    # The window starts at the file's modification time, so `touch` reopens it.
    try:
        started = os.path.getmtime(CLAIM_FILE)
    except OSError:
        return DRY
    return time.time() - started < CLAIM_WINDOW


# ---------------------------------------------------------------------------
# Passwords and sessions
# ---------------------------------------------------------------------------
def hash_pw(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 300_000).hex()
    return salt, digest


def check_pw(state, password):
    if not state.get("pw_salt"):
        return False
    _, digest = hash_pw(password, state["pw_salt"])
    return hmac.compare_digest(digest, state.get("pw_hash", ""))


def new_session():
    token = secrets.token_urlsafe(32)
    with lock:
        s = load_state()
        sessions = s.get("sessions", [])[-4:]
        sessions.append(hashlib.sha256(token.encode()).hexdigest())
        s["sessions"] = sessions
        save_state(s)
    return token


def valid_session(token):
    if not token:
        return False
    h = hashlib.sha256(token.encode()).hexdigest()
    return any(hmac.compare_digest(h, x) for x in load_state().get("sessions", []))


# ---------------------------------------------------------------------------
# Running commands
# ---------------------------------------------------------------------------
def run(args, input_text=None, env=None, timeout=600, log=None):
    """Run a command (never through a shell). Returns (exit code, output)."""
    if DRY:
        time.sleep(0.6)
        out = "[dry run] " + " ".join(args)
        if log:
            log(out)
        return 0, out
    full_env = dict(os.environ, **(env or {}))
    p = subprocess.Popen(args, cwd=STACK, env=full_env, text=True,
                         stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if input_text is not None:
        p.stdin.write(input_text)
        p.stdin.close()
    lines = []
    deadline = time.time() + timeout
    for line in p.stdout:
        line = line.rstrip()
        lines.append(line)
        if log:
            log(line)
        if time.time() > deadline:
            p.kill()
            lines.append("(timed out)")
            break
    p.wait()
    return p.returncode, "\n".join(lines)


def http_json(method, url, body=None, headers=None, timeout=15):
    """Small JSON HTTP client for the apps' local first-run APIs."""
    if DRY:
        time.sleep(0.3)
        return 200, {}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode() or "{}"
            try:
                return r.status, json.loads(raw)
            except ValueError:
                return r.status, {}
    except urllib.error.HTTPError as e:
        return e.code, {}
    except (urllib.error.URLError, OSError):
        return 0, {}


def wait_http(url, timeout, ok=(200,)):
    end = time.time() + timeout
    while time.time() < end:
        code, _ = http_json("GET", url, timeout=5)
        if code in ok:
            return True
        time.sleep(4)
    return False


# ---------------------------------------------------------------------------
# Step 2 — backup space (Hetzner Storage Box)
# ---------------------------------------------------------------------------
def setup_backup(host, user, password):
    key = os.path.join(STACK, "backup", "ssh", "id_ed25519")
    known = os.path.join(STACK, "backup", "ssh", "known_hosts")
    if not DRY:
        os.makedirs(os.path.dirname(key), mode=0o700, exist_ok=True)
        if not os.path.exists(key):
            run(["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "family-stack-backup", "-f", key])
        with open(key + ".pub") as f:
            pub = f.read()
    else:
        pub = "ssh-ed25519 AAAA dry-run"
    ssh_opts = ["-p", "23", "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={known}",
                "-o", "ConnectTimeout=15"]
    # The account password is used once, to install the backup key. It is not stored.
    code, out = run(["sshpass", "-e", "ssh", *ssh_opts, "-o", "PubkeyAuthentication=no",
                     f"{user}@{host}", "install-ssh-key"], input_text=pub, env={"SSHPASS": password}, timeout=60)
    if code != 0:
        return False, "The Storage Box refused the login. Check the username and password, and that SSH support is switched on in the Hetzner Console."
    code, out = run(["ssh", *ssh_opts, "-i", key, "-o", "BatchMode=yes", f"{user}@{host}", "ls"], timeout=60)
    if code != 0:
        return False, "The key was sent but the Storage Box doesn't accept it yet. Wait a minute and try again."
    # The backup container reads this: the Storage Box serves SFTP on port 23.
    if not DRY:
        with open(os.path.join(STACK, "backup", "ssh", "config"), "w") as f:
            f.write(SSH_CONFIG)
        os.chmod(os.path.join(STACK, "backup", "ssh", "config"), 0o600)
    return True, ""


# ---------------------------------------------------------------------------
# Step 3 — Tailscale
# ---------------------------------------------------------------------------
def tailscale_status():
    """Returns dict(running, dns, ip, https) from `tailscale status --json`."""
    if DRY:
        started = ts_proc.get("started_at", 0)
        running = ts_proc["started"] and time.time() - started > 8
        return {"running": running, "dns": "rossi-family.tail1234.ts.net", "ip": "100.64.0.7", "https": running}
    code, out = run(["tailscale", "status", "--json"], timeout=20)
    try:
        st = json.loads(out)
    except ValueError:
        return {"running": False, "dns": "", "ip": "", "https": False}
    me = st.get("Self") or {}
    ips = [ip for ip in me.get("TailscaleIPs") or [] if "." in ip]
    return {
        "running": st.get("BackendState") == "Running",
        "dns": (me.get("DNSName") or "").rstrip("."),
        "ip": ips[0] if ips else "",
        "https": bool(st.get("CertDomains")),
    }


def start_tailscale(hostname):
    if ts_proc["started"]:
        return
    ts_proc.update(started=True, started_at=time.time(), url=None, error=None)
    if DRY:
        ts_proc["url"] = "https://login.tailscale.com/a/dry-run-example"
        return

    def worker():
        p = subprocess.Popen(["tailscale", "up", f"--hostname={hostname}", "--accept-dns=false", "--timeout=0"],
                             text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for line in p.stdout:
            m = re.search(r"https://login\.tailscale\.com/\S+", line)
            if m:
                ts_proc["url"] = m.group(0)
        p.wait()
        if p.returncode != 0 and not tailscale_status()["running"]:
            ts_proc["error"] = "Tailscale didn't connect. Try again."
            ts_proc["started"] = False

    threading.Thread(target=worker, daemon=True).start()


# ---------------------------------------------------------------------------
# Step 4 — install
# ---------------------------------------------------------------------------
STEPS = [
    ("config", "Write the settings"),
    ("pull", "Download the apps (the longest step)"),
    ("start", "Start the apps"),
    ("serve", "Publish the apps to your family's devices"),
    ("accounts", "Create the admin accounts"),
    ("backup", "Prepare the encrypted backup"),
]
progress = {"status": "idle", "step": None, "done": [], "log": [], "notes": []}


def log(line):
    progress["log"] = (progress["log"] + [line])[-60:]


def env_file(state, ts):
    gen = lambda n: secrets.token_urlsafe(n)[:n]
    old = read_env()
    secret = lambda k, n: old.get(k) or gen(n)
    dns = ts["dns"]
    url = {key: (f"https://{dns}" if port == 443 else f"https://{dns}:{port}") for key, _, port, _, _ in APPS}
    backup = state.get("backup", {})
    values = {
        "COMPOSE_PROFILES": "backup" if backup.get("status") == "ok" else "",
        "DOMAIN": "tailscale.invalid",
        "TZ": state.get("tz") or "UTC",
        "PUID": "1000",
        "PGID": "1000",
        "NEXTCLOUD_ADMIN_USER": "admin",
        "NEXTCLOUD_ADMIN_PASSWORD": memory["password"] or "",
        "NEXTCLOUD_HOST": f"{dns}:8443",
        "HETZNER_STORAGE_HOST": backup.get("host", ""),
        "HETZNER_STORAGE_USER": backup.get("user", ""),
        "RESTIC_PASSWORD": secret("RESTIC_PASSWORD", 40),
        "IMMICH_DB_PASSWORD": secret("IMMICH_DB_PASSWORD", 32),
        "NEXTCLOUD_DB_PASSWORD": secret("NEXTCLOUD_DB_PASSWORD", 32),
        "VAULTWARDEN_ADMIN_TOKEN": secret("VAULTWARDEN_ADMIN_TOKEN", 48),
        "VAULTWARDEN_SIGNUPS_ALLOWED": "true",
        "DNS_BIND": ts["ip"],
        "HOMEPAGE_ALLOWED_HOSTS": f"{dns}:8448",
        "URL_PHOTOS": url["photos"], "URL_FILES": url["files"], "URL_PASSWORDS": url["passwords"],
        "URL_MEDIA": url["media"], "URL_BOOKS": url["books"], "URL_DNS": url["dns"],
        "URL_STATUS": url["status"], "URL_HOME": url["home"],
    }
    lines = ["# Written by the selfhost.family browser setup. Keep this file private:",
             "# it holds the passwords of your family's stack.", ""]
    lines += [f"{k}={v}" for k, v in values.items()]
    return "\n".join(lines) + "\n"


def read_env():
    out = {}
    try:
        with open(os.path.join(STACK, ".env")) as f:
            for line in f:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.rstrip("\n").split("=", 1)
                    out[k.strip()] = v
    except OSError:
        pass
    return out


def run_install():
    state = load_state()
    ts = tailscale_status()
    pw = memory["password"]
    email = state.get("email", "")
    progress.update(status="running", done=[], log=[], notes=[])
    try:
        def step(key):
            progress["step"] = key

        def finish(key):
            progress["done"].append(key)

        # 1. settings
        step("config")
        if not DRY:
            with open(os.path.join(STACK, ".env"), "w") as f:
                f.write(env_file(state, ts))
            os.chmod(os.path.join(STACK, ".env"), 0o600)
            for d in ["data/immich/library", "data/immich/model-cache", "data/immich/postgres", "data/immich/redis",
                      "data/vaultwarden", "data/nextcloud/html", "data/nextcloud/db", "data/nextcloud/redis",
                      "data/jellyfin/config", "data/jellyfin/cache", "data/audiobookshelf/config",
                      "data/audiobookshelf/metadata", "data/adguardhome/work", "data/adguardhome/conf",
                      "data/uptime-kuma", "data/diun", "media", "audiobooks", "podcasts", "backup/ssh"]:
                os.makedirs(os.path.join(STACK, d), exist_ok=True)
        finish("config")

        # 2-3. download and start
        step("pull")
        code, _ = run(["docker", "compose", "pull", "--quiet"], log=log, timeout=3600)
        if code != 0:
            raise RuntimeError("Downloading the apps failed. Check the server's internet connection and press Retry.")
        finish("pull")
        step("start")
        code, _ = run(["docker", "compose", "up", "-d"], log=log, timeout=900)
        if code != 0:
            raise RuntimeError("Starting the apps failed. Press Retry; if it fails again, the log below says why.")
        finish("start")

        # 4. publish on the tailnet
        step("serve")
        for key, label, port, local, _ in APPS:
            run(["tailscale", "serve", "--bg", f"--https={port}", f"http://127.0.0.1:{local}"], log=log, timeout=60)
        run(["tailscale", "serve", "--bg", f"--https={PANEL_PORT}", f"http://127.0.0.1:{LISTEN[1]}"], log=log, timeout=60)
        finish("serve")

        # 5. first-run accounts, one password for the whole family
        step("accounts")
        notes = []
        if wait_http("http://127.0.0.1:2283/api/server/ping", 900):
            code, _ = http_json("POST", "http://127.0.0.1:2283/api/auth/admin-sign-up",
                                {"email": email, "password": pw, "name": state.get("name", "Admin")})
            notes.append(("Photos", "ok" if code in (200, 201) else "Create the admin account on first visit."))
        else:
            notes.append(("Photos", "Still starting. Create the admin account on first visit."))
        if wait_http("http://127.0.0.1:3001/control/install/get_addresses", 300):
            code, _ = http_json("POST", "http://127.0.0.1:3001/control/install/configure", {
                "web": {"ip": "0.0.0.0", "port": 80}, "dns": {"ip": "0.0.0.0", "port": 53},
                "username": "admin", "password": pw})
            notes.append(("Ad blocking", "ok" if code == 200 else "Finish its setup on first visit."))
        if wait_http("http://127.0.0.1:8096/health", 300):
            base = "http://127.0.0.1:8096"
            http_json("POST", f"{base}/Startup/Configuration",
                      {"UICulture": "en-US", "MetadataCountryCode": "US", "PreferredMetadataLanguage": "en"})
            http_json("GET", f"{base}/Startup/User")
            c1, _ = http_json("POST", f"{base}/Startup/User", {"Name": "admin", "Password": pw})
            http_json("POST", f"{base}/Startup/RemoteAccess", {"EnableRemoteAccess": True, "EnableAutomaticPortMapping": False})
            c2, _ = http_json("POST", f"{base}/Startup/Complete")
            notes.append(("Movies", "ok" if c1 in (200, 204) and c2 in (200, 204) else "Finish its setup on first visit."))
        if wait_http("http://127.0.0.1:13378/status", 300):
            code, _ = http_json("POST", "http://127.0.0.1:13378/init",
                                {"newRoot": {"username": "admin", "password": pw}})
            notes.append(("Audiobooks", "ok" if code == 200 else "Create the admin account on first visit."))
        progress["notes"] = notes
        finish("accounts")

        # 6. backup repository
        step("backup")
        if state.get("backup", {}).get("status") == "ok":
            # The image creates the repository on first contact; extra arguments go straight to restic.
            code, _ = run(["docker", "compose", "run", "--rm", "backup", "snapshots"], log=log, timeout=300)
            if code != 0:
                progress["notes"].append(("Backup", "Couldn't reach the backup repository. See selfhost.family/guides/troubleshooting/."))
        finish("backup")

        # AdGuard binds DNS to the Tailscale address; after a reboot, start it once that address exists.
        if not DRY:
            shutil.copy(os.path.join(STACK, "setup", "family-dns.service"), "/etc/systemd/system/family-dns.service")
        run(["systemctl", "daemon-reload"], timeout=30)
        run(["systemctl", "enable", "family-dns.service"], timeout=30)

        progress.update(status="done", step=None)
        update_state(installed=True, installed_at=int(time.time()), notes=progress["notes"])
    except Exception as e:  # noqa: BLE001 — shown to the user, who can retry
        progress.update(status="failed", error=str(e))
        log(f"ERROR: {e}")


def close_public_door():
    """After setup: stop the public HTTPS proxy and close ports 80/443."""
    run(["docker", "rm", "-f", "family-setup-proxy"], timeout=60)
    run(["ufw", "delete", "allow", "80/tcp"], timeout=30)
    run(["ufw", "delete", "allow", "443/tcp"], timeout=30)
    update_state(public_closed=True)


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
CSS = """
:root{--ink:#0b1633;--ink2:#3a4766;--blue:#1d48d8;--sky:#3f74f5;--soft:#eef3ff;--sun:#ffcc33;--line:#dbe3f3;--bad:#b2361b}
*{box-sizing:border-box}html{background:#dbe8ff}body{margin:0;min-height:100vh;font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);
background:linear-gradient(180deg,#1d48d8 0,#3f74f5 40%,#8fb4ff 75%,#dbe8ff 100%) fixed}
.top{display:flex;align-items:center;gap:10px;padding:22px clamp(16px,4vw,40px);color:#fff;font-weight:800;font-size:19px;letter-spacing:-.02em}
.dot{width:22px;height:12px;border-radius:9px;background:#fff;position:relative}.dot:before{content:"";position:absolute;width:11px;height:11px;border-radius:50%;background:#fff;left:4px;top:-6px}
main{width:min(720px,100% - 32px);margin:12px auto 60px}
.steps{display:flex;gap:6px;margin:0 0 16px;padding:0;list-style:none;flex-wrap:wrap}
.steps li{padding:6px 11px;border-radius:999px;background:#ffffff2e;color:#fff;font-size:13px;font-weight:600}
.steps li.on{background:#fff;color:var(--ink)}.steps li.ok{background:var(--sun);color:var(--ink)}
.card{background:#fff;border-radius:26px;padding:clamp(22px,5vw,42px);box-shadow:0 40px 90px -50px #0b1633aa}
h1{margin:0 0 8px;font-size:clamp(28px,5vw,40px);line-height:1.08;letter-spacing:-.03em}
h2{margin:30px 0 8px;font-size:21px;letter-spacing:-.02em}
p{margin:0 0 14px;color:var(--ink2)}.lead{font-size:18px}
label{display:block;margin:16px 0 6px;font-weight:650;font-size:14px}
input{width:100%;padding:13px 14px;border:1.5px solid var(--line);border-radius:12px;font:inherit;background:#fbfcff}
input:focus{outline:3px solid #ffcc3399;border-color:var(--blue)}
.hint{font-size:13.5px;color:#5d6886;margin-top:6px}
.btn{display:inline-flex;align-items:center;gap:8px;margin-top:22px;padding:14px 22px;border:0;border-radius:999px;background:var(--sun);color:var(--ink);font:700 16px/1 system-ui,sans-serif;cursor:pointer;text-decoration:none}
.btn.dark{background:var(--ink);color:#fff}.btn.ghost{background:var(--soft);color:var(--ink)}
.row{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
.err{padding:12px 14px;border-radius:12px;background:#ffe9e3;color:var(--bad);font-weight:600;margin:14px 0}
.box{padding:16px 18px;border-radius:16px;background:var(--soft);margin:16px 0}
ol.todo{padding-left:20px;color:var(--ink2)}ol.todo li{margin:6px 0}
.prog{list-style:none;padding:0;margin:18px 0}.prog li{display:flex;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line);color:#8a94b0}
.prog li.ok{color:var(--ink)}.prog li.ok:before{content:"✓";color:#17744a;font-weight:800}
.prog li.now{color:var(--ink);font-weight:700}.prog li.now:before{content:"";width:12px;height:12px;border-radius:50%;border:2px solid var(--blue);border-right-color:transparent;animation:spin .8s linear infinite}
.prog li.wait:before{content:"";width:12px;height:12px;border-radius:50%;border:2px solid #c9d3ea}
@keyframes spin{to{transform:rotate(360deg)}}
pre{max-height:180px;overflow:auto;padding:12px;border-radius:12px;background:var(--ink);color:#cfd8f5;font-size:12px;white-space:pre-wrap}
table{width:100%;border-collapse:collapse;margin:10px 0}td{padding:10px 6px;border-bottom:1px solid var(--line);vertical-align:top;font-size:14.5px}
td a{color:var(--blue);font-weight:650;word-break:break-all}code{font:13px ui-monospace,monospace;background:var(--soft);padding:2px 6px;border-radius:6px;word-break:break-all}
.secret{font:15px ui-monospace,monospace;background:var(--ink);color:var(--sun);padding:12px 14px;border-radius:12px;word-break:break-all}
"""

STEP_NAMES = ["Claim", "Backup", "Tailscale", "Install", "Done"]


def page(title, body, step=None, refresh=None):
    nav = ""
    if step is not None:
        items = []
        for i, n in enumerate(STEP_NAMES):
            cls = "ok" if i < step else ("on" if i == step else "")
            items.append(f'<li class="{cls}">{i + 1}. {n}</li>')
        nav = f'<ol class="steps">{"".join(items)}</ol>'
    meta = f'<meta http-equiv="refresh" content="{refresh}">' if refresh else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">{meta}<title>{html.escape(title)} · selfhost.family setup</title><style>{CSS}</style></head>
<body><div class="top"><span class="dot"></span>selfhost.family setup</div><main>{nav}<div class="card">{body}</div></main></body></html>"""


def esc(v):
    return html.escape(str(v or ""), quote=True)


def p_claim(error="", form=None):
    form = form or {}
    err = f'<div class="err">{esc(error)}</div>' if error else ""
    return page("Claim your server", f"""
<h1>Welcome. This server is about to become your family's cloud.</h1>
<p class="lead">First, make it yours. The password you choose here also becomes the admin password of every app.</p>{err}
<form method="post" action="/claim">
<label for="name">Family name</label><input id="name" name="name" required maxlength="40" value="{esc(form.get('name'))}" placeholder="The Rossis">
<p class="hint">Used to name the server, for example <code>rossi-family</code>.</p>
<label for="email">Your email</label><input id="email" name="email" type="email" required value="{esc(form.get('email'))}" placeholder="you@example.com">
<p class="hint">Your login for the photo app. Nothing is sent to this address.</p>
<label for="pw">Family admin password</label><input id="pw" name="pw" type="password" required minlength="12" autocomplete="new-password">
<p class="hint">At least 12 characters. Write it down: you'll need it for the apps.</p>
<label for="pw2">Repeat the password</label><input id="pw2" name="pw2" type="password" required minlength="12" autocomplete="new-password">
<input type="hidden" name="tz" id="tz">
<button class="btn" type="submit">Claim this server →</button></form>
<script>try{{document.getElementById('tz').value=Intl.DateTimeFormat().resolvedOptions().timeZone}}catch(e){{}}</script>""", step=0)


def p_closed():
    return page("Setup is closed", """<h1>The setup window has closed</h1>
<p>For safety, a new server can be claimed only during the first 3 hours after it starts.</p>
<p>To reopen it, log in to the server over SSH and run <code>touch /opt/family-stack/setup/claim-open</code>, then reload this page.</p>""")


def p_login(error=""):
    err = f'<div class="err">{esc(error)}</div>' if error else ""
    return page("Log in", f"""<h1>Log in to continue the setup</h1>{err}
<form method="post" action="/login"><label for="pw">Family admin password</label>
<input id="pw" name="pw" type="password" required autofocus><button class="btn" type="submit">Log in →</button></form>""")


def p_backup(error="", form=None):
    form = form or {}
    err = f'<div class="err">{esc(error)}</div>' if error else ""
    return page("Backup space", f"""
<h1>Connect the backup space</h1>
<p class="lead">Every night at 03:00 the server sends an encrypted copy of everything to a Hetzner Storage Box.</p>
<ol class="todo"><li>In the Hetzner Console, order a <b>Storage Box</b> (1 TB is plenty to start).</li>
<li>In its settings, switch on <b>SSH support</b>.</li>
<li>Copy its server address, username and password here.</li></ol>{err}
<form method="post" action="/backup">
<label for="host">Server address</label><input id="host" name="host" value="{esc(form.get('host'))}" placeholder="u123456.your-storagebox.de" required>
<label for="user">Username</label><input id="user" name="user" value="{esc(form.get('user'))}" placeholder="u123456" required>
<label for="password">Password</label><input id="password" name="password" type="password" required>
<p class="hint">Used once to install a backup key, then forgotten.</p>
<div class="row"><button class="btn" type="submit" name="action" value="save">Connect →</button></div></form>
<form method="post" action="/backup"><button class="btn ghost" type="submit" name="action" value="skip">Skip for now</button>
<p class="hint">Without a backup, a broken server means lost photos. You can add it later: see selfhost.family/guides/backup/.</p></form>""", step=1)


def p_tailscale(state):
    ts = tailscale_status()
    if ts["running"] and not ts["https"]:
        body = f"""<h1>One switch in Tailscale</h1>
<p class="lead">Your server joined your Tailscale network as <code>{esc(ts['dns'])}</code>. The apps need HTTPS certificates, which Tailscale keeps off until you switch them on.</p>
<ol class="todo"><li>Open <a href="https://login.tailscale.com/admin/dns" target="_blank" rel="noopener">the DNS page of your Tailscale admin</a>.</li>
<li>Under <b>HTTPS Certificates</b>, click <b>Enable HTTPS</b>.</li><li>Come back and press the button.</li></ol>
<form method="get" action="/"><button class="btn" type="submit">I switched it on →</button></form>"""
        return page("Tailscale", body, step=2)
    if not ts_proc["started"]:
        body = """<h1>Give your family a private network</h1>
<p class="lead">Tailscale connects the server to your family's phones and computers. The apps will be reachable only from those devices, so you don't need a domain or any public port.</p>
<ol class="todo"><li>Press the button. A Tailscale login link appears.</li><li>Log in or create a free Tailscale account (up to 6 people, any number of devices).</li>
<li>Approve the server. This page moves on by itself.</li></ol>
<form method="post" action="/tailscale"><button class="btn" type="submit">Connect Tailscale →</button></form>"""
        return page("Tailscale", body, step=2)
    url = ts_proc.get("url")
    err = f'<div class="err">{esc(ts_proc["error"])}</div>' if ts_proc.get("error") else ""
    link = (f'<a class="btn dark" href="{esc(url)}" target="_blank" rel="noopener">Open the Tailscale login →</a>'
            if url else '<p>Preparing the login link…</p>')
    return page("Tailscale", f"""<h1>Log in to Tailscale</h1>{err}
<p class="lead">Open the link, log in, and approve the new device. Keep this page open: it continues by itself.</p>{link}""",
                step=2, refresh=4)


def p_install():
    st = progress["status"]
    if st == "idle":
        return page("Install", """<h1>Ready to install</h1>
<p class="lead">The server downloads and starts the family apps. It takes 5 to 15 minutes, mostly for downloading.</p>
<form method="post" action="/install"><button class="btn" type="submit">Install the apps →</button></form>""", step=3)
    items = []
    for key, label in STEPS:
        cls = "ok" if key in progress["done"] else ("now" if key == progress["step"] else "wait")
        items.append(f'<li class="{cls}">{esc(label)}</li>')
    err = ""
    retry = ""
    if st == "failed":
        err = f'<div class="err">{esc(progress.get("error"))}</div>'
        retry = '<form method="post" action="/install"><button class="btn" type="submit">Retry</button></form>'
    tail = esc("\n".join(progress["log"][-14:]))
    logbox = f"<pre>{tail}</pre>" if tail else ""
    return page("Installing", f"""<h1>{'Installing your family cloud' if st == 'running' else 'Something went wrong'}</h1>
<ul class="prog">{''.join(items)}</ul>{err}{retry}{logbox}""", step=3, refresh=4 if st == "running" else None)


def p_done(state):
    ts = tailscale_status()
    dns = ts["dns"]
    env = read_env()
    notes = dict(state.get("notes") or progress.get("notes") or [])
    rows = []
    for key, label, port, _, tip in APPS:
        url = f"https://{dns}" if port == 443 else f"https://{dns}:{port}"
        short = label.split(" (")[0]
        note = notes.get(short)
        extra = f'<br><span class="hint">{esc(note)}</span>' if note and note != "ok" else ""
        rows.append(f'<tr><td><b>{esc(label)}</b><br><span class="hint">{esc(tip)}</span>{extra}</td>'
                    f'<td><a href="{esc(url)}" target="_blank" rel="noopener">{esc(url)}</a></td></tr>')
    backup_ok = state.get("backup", {}).get("status") == "ok"
    restic = (f'<p><b>Backup password.</b> Without it, nobody can restore the backup. Write it on paper and keep it at home.</p>'
              f'<div class="secret">{esc(env.get("RESTIC_PASSWORD"))}</div>') if backup_ok else \
             '<div class="err">No backup is configured yet. Until it is, a broken server means lost photos.</div>'
    door = ""
    if not state.get("public_closed"):
        door = """<div class="box"><b>Last step: close the public setup page.</b>
<p>After this, this page is reachable only from your family's devices, at the panel address below.</p>
<form method="post" action="/close"><button class="btn dark" type="submit">Close the public page</button></form></div>"""
    return page("Done", f"""<h1>Your family cloud is running</h1>
<p class="lead">Log in to every app with <b>admin</b> (or your email for Photos) and your family admin password.</p>
{door}
<h2>Your apps</h2><p class="hint">These addresses work only on devices connected to your Tailscale.</p>
<table>{''.join(rows)}</table>
<h2>On each phone</h2><ol class="todo">
<li>Install <b>Tailscale</b> and log in with the same account you used here (or invite family members from the Tailscale admin).</li>
<li>Install <b>Immich</b>. Server address: <code>https://{esc(dns)}</code>. Log in with your email and password, then turn on backup.</li>
<li>In Immich, create an account for each family member from Administration → Users.</li></ol>
<h2>Keep these safe</h2>{restic}
<p style="margin-top:14px"><b>Password manager admin token</b> (rarely needed):</p><div class="secret">{esc(env.get("VAULTWARDEN_ADMIN_TOKEN"))}</div>
<h2>Optional: block ads on every device</h2>
<p>In the Tailscale admin, open DNS → Nameservers → Add nameserver → Custom, enter <code>{esc(ts['ip'])}</code> and switch on <b>Override DNS servers</b>.</p>
<p class="hint">Setup panel from now on: <code>https://{esc(dns)}:{PANEL_PORT}</code></p>""", step=4)


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------
NAME_RE = re.compile(r"[^a-z0-9]+")


class Handler(BaseHTTPRequestHandler):
    server_version = "family-setup"

    def log_message(self, fmt, *args):  # quieter logs, no form data
        pass

    # helpers
    def session(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return c["fs_session"].value if "fs_session" in c else None

    def authed(self):
        return valid_session(self.session())

    def send(self, body, code=200, cookie=None, ctype="text/html; charset=utf-8"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie:
            self.send_header("Set-Cookie", f"fs_session={cookie}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=86400")
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, to="/", cookie=None):
        self.send_response(303)
        self.send_header("Location", to)
        if cookie:
            self.send_header("Set-Cookie", f"fs_session={cookie}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=86400")
        self.end_headers()

    def form(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 20_000:
            return {}
        raw = self.rfile.read(n).decode(errors="replace")
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}

    # routes
    def do_GET(self):
        state = load_state()
        if self.path.startswith("/api/status"):
            return self.send(json.dumps({"install": progress["status"]}), ctype="application/json")
        if not state.get("claimed"):
            return self.send(p_claim() if claim_window_open() else p_closed())
        if not self.authed():
            return self.send(p_login())
        if "backup" not in state:
            return self.send(p_backup())
        if not state.get("installed") and progress["status"] == "idle":
            ts = tailscale_status()
            if not (ts["running"] and ts["https"]):
                return self.send(p_tailscale(state))
        if not state.get("installed"):
            return self.send(p_install())
        return self.send(p_done(state))

    def do_POST(self):
        state = load_state()
        f = self.form()
        if self.path == "/claim":
            if state.get("claimed") or not claim_window_open():
                return self.redirect()
            name = f.get("name", "").strip()
            email = f.get("email", "").strip()
            pw, pw2 = f.get("pw", ""), f.get("pw2", "")
            slug = NAME_RE.sub("-", re.sub(r"^the\s+", "", name.lower())).strip("-")[:40]
            if not slug:
                return self.send(p_claim("Enter a family name with at least one letter or number.", f))
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                return self.send(p_claim("Enter a valid email address.", f))
            if len(pw) < 12:
                return self.send(p_claim("The password needs at least 12 characters.", f))
            if pw != pw2:
                return self.send(p_claim("The two passwords don't match.", f))
            host = slug if slug.endswith("family") else f"{slug}-family"
            salt, digest = hash_pw(pw)
            tz = f.get("tz", "")
            tz = tz if re.fullmatch(r"[A-Za-z_]+(/[A-Za-z0-9_+-]+){0,2}", tz or "") else "UTC"
            update_state(claimed=True, name=name, host=host[:60], email=email, pw_salt=salt, pw_hash=digest, tz=tz)
            memory["password"] = pw
            return self.redirect(cookie=new_session())
        if self.path == "/login":
            if check_pw(state, f.get("pw", "")):
                memory["password"] = f.get("pw")
                return self.redirect(cookie=new_session())
            time.sleep(1.5)
            return self.send(p_login("That password isn't right."))
        if not self.authed():
            return self.redirect()
        if self.path == "/backup":
            if f.get("action") == "skip":
                update_state(backup={"status": "skipped"})
                return self.redirect()
            host, user, password = f.get("host", "").strip().lower(), f.get("user", "").strip(), f.get("password", "")
            if not re.fullmatch(r"u\d+\.your-storagebox\.de", host):
                return self.send(p_backup("The server address looks like u123456.your-storagebox.de.", f))
            if not re.fullmatch(r"u\d+(-sub\d+)?", user):
                return self.send(p_backup("The username looks like u123456.", f))
            ok, msg = setup_backup(host, user, password)
            if not ok:
                return self.send(p_backup(msg, f))
            update_state(backup={"status": "ok", "host": host, "user": user})
            return self.redirect()
        if self.path == "/tailscale":
            start_tailscale(state.get("host", "family-cloud"))
            return self.redirect()
        if self.path == "/install":
            if progress["status"] == "running" or state.get("installed"):
                return self.redirect()
            if not memory["password"]:
                return self.send(p_login("Log in again to start the install."))
            threading.Thread(target=run_install, daemon=True).start()
            time.sleep(0.3)
            return self.redirect()
        if self.path == "/close":
            if state.get("installed"):
                threading.Thread(target=close_public_door, daemon=True).start()
                time.sleep(0.5)
            return self.redirect()
        self.send("Not found", 404, ctype="text/plain")


def main():
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    if not DRY and os.geteuid() != 0:
        raise SystemExit("Run as root (it manages Docker, Tailscale and the firewall).")
    srv = ThreadingHTTPServer(LISTEN, Handler)
    print(f"family-setup listening on http://{LISTEN[0]}:{LISTEN[1]}" + (" (dry run)" if DRY else ""), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
