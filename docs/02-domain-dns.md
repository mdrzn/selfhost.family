# Domain, DNS, and Tailscale

## DNS records — the simple version

If your DNS host supports wildcards (Cloudflare, Porkbun, NameCheap,
Hetzner DNS, almost all of them):

```
*.family.example.com    A    <your-server-ip>    TTL 300
family.example.com      A    <your-server-ip>    TTL 300
```

That's it. Apex `A` + wildcard `A`, both pointing at your server.

## Eight individual records (if wildcards aren't allowed)

If your provider rejects wildcards on the apex (Google Domains used
to do this; Squarespace still does):

```
home.family.example.com         A    <ip>
photos.family.example.com       A    <ip>
files.family.example.com        A    <ip>
passwords.family.example.com    A    <ip>
media.family.example.com        A    <ip>
books.family.example.com        A    <ip>
dns.family.example.com          A    <ip>
status.family.example.com       A    <ip>
```

Plus the apex if you want `https://family.example.com` to work.

## Cloudflare: turn the proxy OFF for these records

The orange cloud (proxy) breaks Caddy's HTTP-01 ACME challenge for
Let's Encrypt. Click each record → set to **DNS only (grey cloud)**.

You can re-enable the proxy later, but only with DNS-01 challenges
+ a Cloudflare API token in Caddy — covered in the Kit.

## Tailscale — accessing your stack from anywhere

After your stack is up and you've installed Tailscale on the host:

```bash
sudo tailscale up --hostname=family-stack --advertise-tags=tag:family
```

In your [Tailscale admin panel](https://login.tailscale.com/admin/machines),
authorize the device. Install the Tailscale app on each family
member's phone + laptop; they log into the same Tailnet.

Now from anywhere, your phone hits `https://photos.YOURDOMAIN` and
the request flows through the Tailnet to the server. Even from a
coffee shop wifi behind a stubborn NAT.

### MagicDNS bonus

Enable [MagicDNS](https://tailscale.com/kb/1081/magicdns/) in
Tailscale settings. Now `family-stack` (just the hostname) resolves
to your server inside the Tailnet. Open `http://family-stack:8083`
to hit Nextcloud directly — no public domain needed.

For HTTPS inside the Tailnet, enable [Tailscale HTTPS](https://tailscale.com/kb/1153/enabling-https/).
You get a `family-stack.tail<scale>.ts.net` URL with a real cert.

### Subnet router (optional, advanced)

If you want devices behind your home router to also be reachable from
phones via Tailscale (printer, IoT devices, etc.):

```bash
sudo tailscale up --advertise-routes=192.168.1.0/24
```

Then in the admin panel approve the advertised route.

## Why we don't use Cloudflare Tunnel

Tailscale is end-to-end, peer-to-peer mesh. Cloudflare Tunnel routes
your family's photo uploads through Cloudflare's infrastructure — fine
for most people but contradicts "own your data" framing. Tailscale's
control plane sees only metadata (who's connected to whom), never
content.
