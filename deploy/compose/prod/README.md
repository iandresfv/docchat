# One server: Docker Compose behind a Cloudflare Tunnel

DocChat on a single small host (2 vCPU, 4 GB of RAM, 40 GB of disk), with no port open to the
internet. `cloudflared` opens an outbound connection to Cloudflare, and Cloudflare sends the
site's traffic down it to nginx, which serves the app and proxies `/api`.

```
browser ─HTTPS─▶ Cloudflare ─tunnel─▶ cloudflared ─▶ client (nginx) ─/api─▶ api ─▶ postgres
                                                                           worker ─▶ redis
                                                                                   ─▶ storage volume
```

| File | What it does |
|---|---|
| `compose.yaml` | The stack. Images are `ghcr.io/iandresfv/docchat-{api,client}:$DOCCHAT_VERSION` |
| `.env.example` | The settings and secrets; copied to `.env` |
| `deploy.sh <version>` | Pull, back up, migrate, start, wait until healthy; start the previous version again if not |
| `update.sh` | Deploy the latest GitHub release if it is not running. Run every five minutes by a timer |
| `backup.sh [name]` | `pg_dump` to `backups/`; keeps 7 daily dumps and 3 taken before deploys |
| `restore.sh <dump>` | Replace the database with a dump |
| `systemd/` | Timers for `update.sh` (every 5 minutes) and `backup.sh` (daily, 04:00 UTC) |

## Before the first deploy

1. **Images.** Both GHCR packages, `docchat-api` and `docchat-client`, must be public (Package
   settings → Change visibility), or the host must `docker login ghcr.io` with a token that can
   read them.
2. **Tunnel.** In Cloudflare Zero Trust → Networks → Tunnels, create a tunnel and give it a
   public hostname (`docchat.example.com`) whose service is `http://client:8080`. Keep its token.
3. **Rate limit.** In the zone's WAF, a rate limiting rule on `/api/` for that hostname.
4. **OAuth clients.** At Google and GitHub, with the callback URL
   `https://docchat.example.com/api/v1/auth/oauth/<google|github>/callback`.

## The host

As root, once:

```bash
adduser --disabled-password deploy && usermod -aG docker deploy   # after installing Docker
mkdir -p /opt/docchat && chown deploy: /opt/docchat
```

- SSH with keys only, no root login, and a firewall that refuses every inbound connection:
  nothing here listens on a public port.
- `unattended-upgrades` for security patches, and 2 GB of swap.
- Docker Engine with the Compose plugin, from Docker's own repository.

As `deploy`, copy this directory's files to `/opt/docchat`, then:

```bash
cd /opt/docchat
cp .env.example .env && chmod 600 .env   # fill it in
./deploy.sh 1.1.0                        # the first time, by hand
```

Then, as root, the timers:

```bash
cp /opt/docchat/systemd/* /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now docchat-update.timer docchat-backup.timer
```

To try the stack before a release, run the `images` workflow by hand: it publishes
`sha-<commit>` images, and `./deploy.sh sha-<commit>` runs them. Keep `update.sh` paused
(`touch .hold`) meanwhile, or it replaces them with the latest release.

## Operating it

| Task | How |
|---|---|
| A new version | Tag a release; within five minutes `update.sh` deploys it, and the `release` workflow waits for the site to serve it (with the repository variable `SITE_URL` set) |
| Roll back | `touch .hold && ./deploy.sh <previous>`; if the schema changed, also `./restore.sh backups/before-<version>.dump`. `rm .hold` once a fixed release is out |
| Stop all spending now | `docker compose stop api worker`: the site shows its offline banner. Revoking the Anthropic key in the Console is the second brake |
| Logs | `docker compose logs -f api worker`; each service keeps at most 3 × 10 MB |
| A shell in the database | `docker compose exec postgres psql -U docchat` |
| Rotate a secret | Replace it in `.env`, then `docker compose up -d`. A new `JWT_SECRET` ends every access token; refresh sessions survive |
| Try a restore | `./restore.sh backups/<name>.dump` on a copy of the host, or now and then on this one |

The backups live on the same disk as the database: they protect against a bad migration or a
mistake, not against losing the host. The uploaded PDFs are in the `storage` volume and are not
backed up.

Every command reads `DOCCHAT_VERSION`; the scripts set it from `.version`. By hand:
`export DOCCHAT_VERSION=$(cat .version)` first.
