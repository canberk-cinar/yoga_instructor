# Deploying Forma

One host, three containers: Postgres (pgvector), the API and the web app (nginx, which also proxies
`/api/` to the API, so browsers see one origin). Put your TLS terminator or load balancer in front of the
`web` service. The mobile app talks to the same address (`EXPO_PUBLIC_API_URL`).

## First run
1. `cp .env.example .env` and replace every `CHANGE_ME` (JWT secret, document encryption key, SMTP,
   payment keys). The API refuses to start in prod without a real mail backend, the document key and a
   real payment provider.
2. `docker compose up -d --build`. The API applies migrations on start (`YOGA_SKIP_MIGRATIONS=1` skips).
3. Once: `docker compose exec api python seed_admin.py`, then `seed_conditions.py`, `seed_glossary.py`,
   `seed_safety.py` (reference data), as needed.
4. Check `https://<domain>/api/v1/health`, sign in as the admin, send a password-reset mail to yourself.

## Rules that are easy to break
- **One API process** (`--workers 1`, one replica). The housekeeping, lifecycle, push and shorts loops and
  the embedding model run inside it; a second replica would run every job twice.
- The API trusts `X-Forwarded-For` (rate limits are per client address). Keep the API unreachable except
  through nginx / your proxy, and make the outermost proxy overwrite the header.
- Behind a load balancer, uncomment `set_real_ip_from` / `real_ip_header` in `frontend/deploy-nginx.conf`,
  otherwise every user shares the balancer's address and one rate-limit bucket.
- `/docs` and `/openapi.json` exist in the API but are not proxied by the web service. Keep it so.
- Never run with `YOGA_PAYMENT_PROVIDER=fake` or the console / file mail backends in production.

## Data and backups
- Volumes: `db` (Postgres), `files` (`/data`: encrypted trainer documents, progress photos, shorts
  videos), `hf-cache` (the embedding model, can be re-downloaded).
- Back up **both** `db` and `files` together, and the `.env` (the document encryption key: without it the
  stored ID documents cannot be read).
  - Database: `docker compose exec -T db pg_dump -U yoga -Fc yoga > forma-$(date +%F).dump`
  - Files: `docker run --rm -v forma_files:/data -v "$PWD":/out alpine tar czf /out/files-$(date +%F).tgz -C /data .`
- Restore into an empty stack: `docker compose exec -T db pg_restore -U yoga -d yoga --clean --if-exists < forma.dump`
  and untar the files into the `files` volume. Test a restore before you need one.
- Erased accounts stay in backups until the backup expires: keep the backup retention short (KVKK) and
  document it in the privacy notice.

## Upgrades
`git pull && docker compose up -d --build`. Migrations run on start; take a database dump first. To roll
back a release that migrated, restore the dump (downgrades are not guaranteed to be lossless).

## What the stack does not include
LiveKit (live lessons), the push service credentials, a log shipper and monitoring. Set
`YOGA_LIVEKIT_*` to a LiveKit server you run or rent; mobile push needs an Expo project with FCM / APNs.
