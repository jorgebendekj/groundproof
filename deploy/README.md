# Deploying a pilot server (HTTPS, one machine)

Status: **written, not executed** (no Docker daemon in the build sandbox). The application itself, the Hansen adapter, the worker and the backup logic were each run for real; only the container wiring is unverified.

1. Server: Ubuntu 24.04 VPS in the EU, 2 GB RAM or more. Open ports 80 and 443. Install Docker: `curl -fsSL https://get.docker.com | sh`.
2. DNS: an A record (for example `app.yourcompany.com`) pointing to the server IP.
3. Get the code: `git clone https://github.com/jorgebendekj/groundproof /opt/groundproof && cd /opt/groundproof`.
4. `cp .env.production.example .env` and fill `DOMAIN`, `PUBLIC_BASE_URL`, `JWT_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`. Set `CUTOFF_ADAPTER=hansen`.
5. `docker compose -f deploy/docker-compose.prod.yml up -d --build`
6. Open `https://<your domain>/console/` and log in as admin. Client intake page: `https://<your domain>/request/`.
7. Backups: `crontab -e` and add `0 3 * * * cd /opt/groundproof && ./deploy/backup.sh`. Copy `backups/` off the server regularly (a backup on the same disk is not a backup).
8. Updates: `git pull && docker compose -f deploy/docker-compose.prod.yml up -d --build`. The app adds missing database columns by itself on start.

Data: client plot data lives only in the `data` Docker volume on your server (EU). No third-party analytics. Access is logged (audit table).
