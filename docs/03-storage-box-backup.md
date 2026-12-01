# Backups — Hetzner Storage Box + restic

The `backup` service runs `restic` nightly at 03:00, snapshotting
`./data/` to your Hetzner Storage Box over SFTP. Snapshots are
encrypted client-side with `RESTIC_PASSWORD` (in `.env`).

## Retention

Defaults in `docker-compose.yml`:

- 7 daily snapshots
- 4 weekly snapshots
- 6 monthly snapshots

Older snapshots are auto-pruned to save space. Adjust
`RESTIC_FORGET_ARGS` in `docker-compose.yml` if your retention
needs differ.

## What gets backed up

- `./data/` (everything under it, including DB data files)

What is NOT backed up:

- Caches and ML models (excluded via `--exclude`)
- `./media/`, `./audiobooks/`, `./podcasts/` — these can be large
  and aren't typically irreplaceable. If you want them backed up,
  edit `RESTIC_BACKUP_SOURCES` to include them, plus mount them
  read-only into the backup container.

## Saving RESTIC_PASSWORD

This is the encryption key for your backups. **Without it, your
backups are unrecoverable** — restic uses authenticated encryption
and there is no master/escape hatch.

Save it three places:

1. Your `.env` (where it lives anyway).
2. Your password manager once Vaultwarden is set up.
3. **Somewhere offline.** Print it. Tape it inside a drawer. Write
   it in a notebook. This protects you against the "server + Vaultwarden
   are both gone, now how do I restore?" scenario.

## Restore drill — do this once before you need it

You haven't really got backups until you've restored from them.

```bash
# 1. List available snapshots.
docker compose run --rm backup snapshots

# 2. Restore the latest snapshot to a test directory (in the container).
docker compose run --rm \
  -v $(pwd)/restore-test:/restore \
  backup restore latest --target /restore

# 3. Inspect.
ls -la restore-test/source/data/
#    You should see directories for immich, vaultwarden, nextcloud, etc.

# 4. Clean up.
rm -rf restore-test/
```

If that worked, your backups are real.

## Full disaster restore (after the server dies)

Worst case: server gone, but Storage Box and `RESTIC_PASSWORD` still
known.

```bash
# On a fresh box:
git clone https://github.com/mdrzn/selfhost.family /opt/family-stack
cd /opt/family-stack
cp .env.example .env
# Copy your saved .env contents into the new .env (DOMAIN, passwords,
# RESTIC_PASSWORD, HETZNER_STORAGE_*).

./setup.sh
#   Setup will detect the existing backup repo and ask if you want
#   to restore. Answer yes.

# Or do it manually after setup:
docker compose stop
docker compose run --rm -v "$PWD/restore:/restore" backup restore latest --target /restore
# The snapshot holds data/ and your settings (.env) under restore/source/.
# Swap whole folders: merging into a fresh install's data can leave stray database files.
mv data data.new-install && mv restore/source/data data
cp .env .env.new-install && cp restore/source/config/.env .env
docker compose up -d
```

DNS continues to point at the new box's IP (update your DNS records).

## Off-Hetzner backup (paranoia tier)

For genuine 3-2-1 backup (3 copies, 2 media, 1 off-site different
provider), add a second `backup-offsite` container in `docker-compose.yml`
pointing at Backblaze B2 or AWS S3. Same restic, different repository.

We document this pattern in the Kit (€49).

## Monitoring

The `backup` container logs each run. To check:

```bash
docker compose logs --tail 50 backup
```

In Uptime Kuma, set up a "Push" monitor — your backup container can
send a heartbeat to it. Then Uptime Kuma alerts you if a backup is
missed for 26+ hours. We document the exact setup in the Kit.
