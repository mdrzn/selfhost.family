# <a href="https://github.com/mdrzn/selfhost.family/releases"><img align="right" height="20" src="https://shieldcn.dev/github/downloads-all/mdrzn/selfhost.family.svg?split=true&amp;label=downloads" alt="Download delle release"></a> <a href="README.it.md" title="Italiano"><img align="right" width="22" height="22" src="https://github.githubassets.com/images/icons/emoji/unicode/1f1ee-1f1f9.png?v8" alt="IT"></a><a href="README.md" title="English"><img align="right" width="22" height="22" src="https://github.githubassets.com/images/icons/emoji/unicode/1f1ec-1f1e7.png?v8" alt="EN"></a>&nbsp; selfhost.family — Family Stack

Le foto, i file e le password della tua famiglia su un server che controlli tu, con
un backup cifrato ogni notte. Alternative open source a Google Foto e Drive, un gestore di password,
un server per i film, audiolibri e blocco della pubblicità.

Visita [selfhost.family](https://selfhost.family) per il riepilogo.

---

## Installa in tre passaggi, senza riga di comando

> **Stato:** la configurazione da browser è nuova (dicembre 2026) e non è ancora
> stata collaudata dall’inizio alla fine su un server reale. Segnala eventuali problemi.

1. **Crea il server.** Nella [Hetzner Console](https://console.hetzner.com),
   aggiungi un server: Ubuntu 24.04, tipo **CX33** (4 vCPU, 8 GB RAM; se è esaurito,
   scegli qualsiasi tipo con 8 GB RAM). Nel box **Cloud config** incolla una riga:

   ```
   #include https://selfhost.family/install
   ```

2. **Apri la pagina di configurazione.** Dopo circa 5 minuti, apri `http://<server IP>`
   nel browser e segui le istruzioni per prendere il controllo del server, collegare una
   Storage Box Hetzner per i backup, connettere Tailscale e installare le app. Il processo richiede
   da 5 a 15 minuti.

3. **Aggiungi ogni telefono.** Installa Tailscale e Immich, accedi e attiva
   il backup delle foto.

Puoi fare a meno di dominio e DNS. Le app sono accessibili solo dai dispositivi della tua famiglia
tramite [Tailscale](https://tailscale.com) (gratuito fino a 6 persone).

### Cosa fa l'installer

Al primo avvio, la riga precedente indica a [cloud-init](https://cloud-init.io) di scaricare
[`setup/cloud-init.yaml`](./setup/cloud-init.yaml). Prima di procedere, leggi questo file e
i due script che esegue.

- [`setup/cloud-init.yaml`](./setup/cloud-init.yaml) installa Docker,
  Tailscale e alcuni strumenti, poi scarica questo repository su `/opt/family-stack`.
- [`setup/bootstrap.sh`](./setup/bootstrap.sh) chiude il firewall tranne SSH
  e la pagina di configurazione, e avvia la configurazione su `https://<server IP>` con
  un certificato Let's Encrypt per l'indirizzo IP.
- [`setup/wizard.py`](./setup/wizard.py) contiene la pagina di configurazione e usa solo
  la libreria standard di Python. Scrive `.env`, avvia le app, le pubblica
  con `tailscale serve`, crea gli account amministratore e inizializza il
  backup cifrato.

**Note sulla sicurezza**

- La prima persona ad aprire la pagina di configurazione può prelevare il server, e solo
  durante le prime 3 ore dopo l'avvio. Aprilo subito dopo aver creato il server.
- Le password digitate nella pagina di configurazione viaggiano su HTTPS. La password del Storage Box
  viene usata una sola volta per installare una chiave di backup e non viene salvata.
- Una volta completato l'impostazione, la pagina chiude le porte 80 e 443. Solo SSH rimane aperto
  per internet; le app sono accessibili solo tramite Tailscale.

### Cosa costa

Verificato il 30 novembre 2026, prezzi escluso l'IVA:

| | Mensile |
|---|---|
| Server Hetzner CX33 (spesso esaurito) | €8.99 |
| Storage Box di Hetzner, 1 TB, per backup | €3.20 |
| Tailscale Personal, fino a 6 persone | gratuito |
| Dominio | non necessario |

---

## C'è cosa nel box

| App | Sostituisce | Indirizzo dopo l'impostazione |
|---|---|---|
| **Homepage** | (il dashboard mancante) | `home.YOURDOMAIN` |
| **Immich** | Google Photos · iCloud Photos | `photos.YOURDOMAIN` |
| **Vaultwarden** | 1Password Family · iCloud Keychain | `passwords.YOURDOMAIN` |
| **Nextcloud** | Drive · Dropbox · iCloud Drive · Calendar · Contatti | `files.YOURDOMAIN` |
| **Jellyfin** | Plex · Apple TV+ libraries | `media.YOURDOMAIN` |
| **Audiobookshelf** | Audible | `books.YOURDOMAIN` |
| **AdGuard Home** | (nessun equivalente SaaS — DNS adblock + controlli per i minori) | `dns.YOURDOMAIN` |
| **Tailscale** | (nessun equivalente SaaS — mesh VPN) | host-installed |
| **Uptime Kuma** | (monitoraggio servizi) | `status.YOURDOMAIN` |
| **Diun** | (notifiche di aggiornamento) | (background) |
| **Caddy** | (reverse proxy auto-TLS) | (background) |
| **restic** | (backup crittografato fuori sede → Hetzner Storage Box) | (background) |

### Add-on opzionale: stack di acquisizione dei media

Se vuoi che Jellyfin sostituisca *davvero* Netflix (la famiglia cerca una serie
e la ritrova nella propria libreria), puoi attivare un componente aggiuntivo.

| App | Sostituisce | URL dopo l'installazione |
|---|---|---|
| **Seerr** (precedentemente Jellyseerr) | Interfaccia di ricerca "cosa dovrei guardare?" di Netflix | `requests.YOURDOMAIN` |
| **Sonarr** + **Radarr** | (la parte di Netflix dove selezionano cosa mettere nella libreria) | Solo Tailscale |
| **Prowlarr** | gestore degli indexer | Solo Tailscale |
| **qBittorrent** + **Gluetun** | client per scaricare tramite una VPN | solo in locale |
| **Bazarr** | sottotitoli automatici | `subtitles.YOURDOMAIN` |

Esegui con: `docker compose -f docker-compose.yml -f docker-compose.media.yml up -d`

Per la configurazione completa e gli aspetti legali consulta [`docs/06-media-stack.md`](./docs/06-media-stack.md).

---

---

## Impostazione manuale con il tuo dominio

Preferisci il tuo dominio e indirizzi HTTPS pubblici (`photos.yourdomain.com`)?
L'impostazione originale tramite riga di comando funziona ancora. Esegue Caddy con Let's Encrypt
sui sottodomini.

### Cosa ti servirà

- **Un server Hetzner** con 8 GB di RAM, ad esempio un **CX33**.
- **Una Storage Box Hetzner** per backup crittografati fuori sede.
- **Un dominio sotto il tuo controllo.** Va bene qualsiasi registrar.
- **Circa 30 minuti** e familiarità con SSH.

### Passaggi

> La versione completa passo dopo passo è in [`docs/01-fresh-install.md`](./docs/01-fresh-install.md).

```bash
# 1. SSH into your fresh server.

# 2. Clone this repo.
git clone https://github.com/mdrzn/selfhost.family /opt/family-stack
cd /opt/family-stack

# 3. Configure.
cp .env.example .env
$EDITOR .env
#   At minimum, set:
#     DOMAIN=family.example.com
#     ACME_EMAIL=you@example.com
#     HETZNER_STORAGE_HOST=uXXXXX.your-storagebox.de
#     HETZNER_STORAGE_USER=uXXXXX
#   Leave password fields blank — setup.sh generates strong values.

# 4. Run setup (idempotent — re-runnable safely).
./setup.sh
#   You'll be shown an SSH public key to paste into your Hetzner
#   Storage Box's "SSH support" panel, then it'll initialize the
#   encrypted backup repo and start the stack.

# 5. Point your DNS at this server.
#    Easiest: one wildcard A record  *.family.example.com → <server-ip>
#    Otherwise: A records for home, photos, files, passwords, media,
#               books, dns, status — all → <server-ip>

# 6. Done. Visit https://home.family.example.com.
```

Al primo accesso Caddy ottiene automaticamente i certificati Let’s Encrypt
(impiega ~30 secondi per sottodominio — sii paziente).

---

## Impostazioni DNS — la versione breve

La via più veloce: aggiungi **un record A wildcard** al tuo registrar/host DNS:

```
*.family.example.com    A    <your-server's-public-IP>    (TTL: 5min)
```

Cloudflare, Porkbun, NameCheap, tutti permettono di farlo. Alcuni provider
non ammettono i wildcards sui domini apex — in tal caso, aggiungi gli otto
record individuali (`home`, `photos`, `files`, `passwords`, `media`,
`books`, `dns`, `status`).

Una volta che la propagazione è arrivata (spesso <60s, occasionalmente fino a 24h), visita
`https://home.YOURDOMAIN`. Il primo accesso fa scattare Caddy per emettere
Certificati Let's Encrypt.

---

## Tailscale con configurazione manuale

Tailscale NON è presente in docker-compose perché la mesh VPN funziona meglio
installata sul host. Dopo l'installazione esegue:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Visita l'URL che stampa per autenticare il dispositivo con il tuo Tailnet. Ora
il tuo telefono (con Tailscale installato) può raggiungere `https://photos.YOURDOMAIN`
da ovunque — anche quando la tua connessione internet domestica è offline e DNS
punta a un indirizzo IP privato.

Opzionale: con [MagicDNS + HTTPS](https://tailscale.com/kb/1153/enabling-https/) di Tailscale
non hai nemmeno bisogno di un dominio pubblico — `https://family-stack` funziona
da qualsiasi dispositivo nel tuo Tailnet.

---

## Comandi per l'uso quotidiano

```bash
# Show what's running
docker compose ps

# Logs (live tail)
docker compose logs -f immich-server          # one service
docker compose logs -f                        # all services

# Update images (Diun will tell you when they're available)
docker compose pull && docker compose up -d

# Restart a single service
docker compose restart nextcloud

# Run an on-demand backup right now (don't wait for 03:00 cron)
docker compose exec backup backup

# List backups in Hetzner Storage Box
docker compose run --rm backup snapshots

# Restore drill (do this once before you need it)
docker compose run --rm -v "$PWD/restore-test:/restore-test" backup restore latest --target /restore-test
```

---

## Backup e ripristino

Il container `backup` avvia `restic` ogni notte alle 03:00 e invia una
copia cifrata alla Storage Box di Hetzner. Vengono conservate 7 copie giornaliere,
4 settimanali e 6 mensili. Le più vecchie vengono eliminate automaticamente.

I tuoi dati sono crittografati lato client con `RESTIC_PASSWORD` (in `.env`).
**Se perdi la password, perdi l’accesso ai backup.** Salvala nel tuo gestore di
password e conservane una copia offline, ad esempio su carta.

Prova di ripristino completo: [`docs/03-storage-box-backup.md`](./docs/03-storage-box-backup.md).

---

## Aggiornamento delle applicazioni

Gli aggiornamenti automatici rischiano di lasciarti alle prese con un guasto
alle 6 del sabato mattina, quando la nonna non riesce più a vedere le foto dei bambini.

**Diun** controlla le immagini dei container e segnala gli aggiornamenti
su Telegram oppure nei log che puoi consultare con `docker compose logs diun`.
Puoi scegliere tu quando installarli.

```bash
cd /opt/family-stack
docker compose pull
docker compose up -d
```

Prima di passare a una nuova versione principale, soprattutto per Nextcloud e Immich,
leggi le note di rilascio per verificare eventuali incompatibilità.

---

## Cosa NON è incluso

Abbiamo scelto di escludere alcuni componenti.

- **Server di posta elettronica.** Gestire il proprio SMTP è un incubo per la deliverability
  (reputazione IP, DKIM/DMARC, liste di blocco spam). Usa Fastmail, Proton,
  o il tuo fornitore attuale.
- **Un'app per note separata.** Nextcloud Notes lo copre.
- **Aggiornamenti automatici.** Vedi sopra — Diun avvisa, tu decidi.
- **Un menu di piani "starter / pro / max".** Questo è il bundle, punto.
  Se hai bisogno di altro, forka e aggiungilo.

---

## Dimensionamento hardware

L’intero sistema richiede circa 8 GB di RAM. La funzione più esigente è il
riconoscimento facciale di Immich. Il server di riferimento è un **CX33** (4 vCPU, 8 GB di RAM, disco da 80 GB, 8,99 € al mese
IVA esclusa al 30 novembre 2026).

Il disco da 80 GB ospita il sistema, le app e una biblioteca fotografica modesta. Per una
biblioteca più grande, aggiungi un [Hetzner Volume](https://docs.hetzner.com/cloud/volumes/overview)
(prezzo per GB) e montalo come `./data/immich/library` e `./media/`.

---

## Aiuto e risoluzione problemi

- [`docs/01-fresh-install.md`](./docs/01-fresh-install.md) — tour completo da `hcloud server create` al primo caricamento foto.
- [`docs/02-domain-dns.md`](./docs/02-domain-dns.md) — registri DNS, Tailscale, Cloudflare-proxied rispetto a DNS-only.
- [`docs/03-storage-box-backup.md`](./docs/03-storage-box-backup.md) — verifica backup + esercitazione di ripristino.
- [`docs/04-google-photos-to-immich.md`](./docs/04-google-photos-to-immich.md) — migrazione in massa da Google Photos usando `immich-go`.
- [`docs/05-troubleshooting.md`](./docs/05-troubleshooting.md) — conflitti porta 53 su Debian, errori trusted-domains Nextcloud, primo avvio Immich, limiti Let's Encrypt, ecc.
- [`docs/06-media-stack.md`](./docs/06-media-stack.md) — add-on opzionale Sonarr/Radarr/Seerr/qBittorrent/Gluetun per trasformare Jellyfin in un vero sostituto Netflix.

Se la documentazione non risponde alla tua domanda, apri una segnalazione su GitHub.
[github.com/mdrzn/selfhost.family/issues](https://github.com/mdrzn/selfhost.family/issues)

---

## Licenza

AGPL-3.0-or-later — puoi creare un fork, adattarlo e condividerlo. Se rendi una versione modificata disponibile
ad altri, condividi le modifiche con la stessa licenza. Le pull request sono benvenute.

---

## Costruito da esseri umani, su Hetzner

La selezione delle applicazioni è curata da [selfhost.family](https://selfhost.family).
Non riceviamo compensi da Hetzner. Puoi usare anche un altro fornitore.
Il sistema funziona su qualsiasi server Ubuntu con Docker e puoi ripristinare il backup ovunque.
