# Migrating from Google Photos to Immich

Two paths, depending on how much patience you have:

## Path A — `immich-go` (recommended, ~1 hour for a typical library)

`immich-go` is a CLI that talks to your Immich server and uploads
photos from a Google Takeout export, **preserving original dates,
albums, and partner-share metadata**.

### 1. Export from Google Takeout

1. Go to [takeout.google.com](https://takeout.google.com).
2. Click "Deselect all", then select **Google Photos** only.
3. Format: **.zip**, max file size: **50 GB** (the largest option —
   fewer files to download).
4. "Send download link via email" → click **Create export**.
5. Wait. Google needs hours to days depending on library size.
   You'll get an email when each chunk is ready.

### 2. Download the takeout files

Download all chunks to your laptop. They'll be named
`takeout-YYYYMMDDTHHMMSSZ-001.zip`, `-002.zip`, etc.

Do NOT unzip them — `immich-go` reads zips directly.

### 3. Get an Immich API key

In Immich (`https://photos.YOURDOMAIN`), click your profile → Account
Settings → API Keys → New API Key → name it "immich-go". Copy the
key.

### 4. Run immich-go

On your laptop (or anywhere with the takeout files):

```bash
# Install (one-liner for Linux/Mac, see project for Windows):
curl -fsSL https://github.com/simulot/immich-go/releases/latest/download/immich-go_linux_amd64.tar.gz | tar -xz

./immich-go upload \
  --server=https://photos.YOURDOMAIN \
  --api-key=YOUR_API_KEY \
  --from-google-photos \
  ./takeout-*.zip
```

immich-go will:
- Walk every zip, deduplicate, preserve EXIF + Google metadata.
- Upload via Immich's API.
- Recreate albums you had in Google Photos.
- Skip anything that already exists on the server.

A 150 GB library typically takes 2–6 hours over residential upload.
You can ctrl-C and resume — it remembers where it left off.

### 5. Watch progress

Visit `https://photos.YOURDOMAIN` and refresh. New photos appear as
they upload. Face recognition runs in the background once the ML
container catches up (could be hours after the upload finishes).

## Path B — drag-drop in the web UI

Smaller libraries (<5 GB) can be uploaded directly in the web UI:

1. Open `https://photos.YOURDOMAIN`.
2. Click the upload button (top-right).
3. Drag photos onto the page.

You'll lose album structure and miss some metadata, but it's
zero-setup.

## After migration: turn off Google Photos sync

In the Google Photos app on each family phone:

1. Settings → Backup → **turn it off**.
2. (Optional, scary) → "Free up space" deletes local copies that are
   already backed up. **Don't do this until you've verified Immich
   has everything.**

Install the Immich mobile app, log in, enable backup. Now new photos
go to your server instead of Google's.

## Verifying nothing got lost

Compare counts:

```bash
# In Immich web UI: Account Settings → Statistics shows total assets.

# From a Google Takeout JSON (per chunk):
ls takeout-*/Takeout/Google\ Photos/*.{jpg,jpeg,png,heic,mp4} | wc -l
```

These should be within a few % of each other (some files in Takeout
are JSON metadata, not images).

## When things go wrong

- **"Server returned 413: Request Entity Too Large"** — Caddy is
  rejecting big uploads. The `Caddyfile` already sets `request_body
  max_size 50000MB` for `photos.*` — restart Caddy:
  `docker compose restart caddy`.
- **Memory error during ML processing** — servers with 4 GB of RAM struggle
  with large libraries. Stop `immich-machine-learning` during bulk upload:
  `docker compose stop immich-machine-learning`. Start it back up after — it'll
  catch up over the next day.
- **Live Photos / Motion Photos** show as separate files — known
  Immich limitation. There's an ongoing project to merge them.
