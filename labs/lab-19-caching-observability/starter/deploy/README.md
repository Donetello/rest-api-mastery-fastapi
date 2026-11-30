# Deploying the API (Render, from the published image)

Nothing in this repository deploys anything: no account is touched until you follow these steps yourself. The image
is built and published by `.github/workflows/ci.yml` (see the lab README) to `ghcr.io/<owner>/<repo>`, and `render.yaml` is a
Render Blueprint that runs it next to a managed Postgres.

## Steps

1. **Publish an image.** Push your repository (with the workflow at its root) to GitHub, and push to `main`. When the
   `build` job is green, the package `ghcr.io/<owner>/<repo>` exists with the tags `latest` and `<commit sha>`.
2. **Make it pullable.** Either set the package's visibility to public (GitHub: your profile, Packages, the package,
   Package settings), or keep it private and give Render a registry credential: in Render, Account Settings, Registry
   Credentials, add `ghcr.io` with your GitHub user name and a personal access token that can only `read:packages`; then
   add `creds: {fromRegistryCreds: {name: <that credential's name>}}` under `image:` in `render.yaml`.
3. **Edit `render.yaml`.** Replace `OWNER/REPO` in `image.url` with your repository, in lower case. Pin a tag
   (`ghcr.io/owner/repo:<commit sha>`) once you care about which build runs; `latest` follows every push to `main`.
4. **Create the Blueprint.** In Render: New, Blueprint, pick the repository that holds `render.yaml`. Render creates the
   Postgres database `task-db` and the web service `task-api`, generates `SECRET_KEY`, and asks you for the two values
   that are marked `sync: false`: `NOTIFY_BASE_URL` and `CORS_ORIGINS` (see below). Nothing is written to the file.
5. **Wait for the health check.** Render calls `/api/v1/health` (the `healthCheckPath`); the container applies the
   migrations (`alembic upgrade head`) before it starts the server, so a fresh database gets its tables on the first start.
   Open `https://<your service>.onrender.com/docs` and register an account. (Free instances sleep when idle and the free
   database expires after a while: fine for a demo, not for anything you care about.)
6. **Roll back or update.** Push to `main` and let CI publish a new `latest`, then deploy the service again in Render, or
   point `image.url` at an older commit tag.

## How the database URL gets to the app

The app opens its database with `postgresql+asyncpg://` (the asyncpg driver). Render's `connectionString` property is
a plain `postgresql://user:password@host:port/database` URL. `render.yaml` passes it as `DATABASE_URL` unchanged, and
`app/config.py` rewrites the scheme itself: a `postgres://` or `postgresql://` URL becomes `postgresql+asyncpg://` (a URL
that already names the driver is left alone). Nothing else in the URL is touched; if your provider adds query options
such as `?sslmode=require`, asyncpg wants `?ssl=require` instead, so change that part by hand.

## Liveness or readiness for the health check

`render.yaml` keeps `healthCheckPath: /api/v1/health`, the **liveness** route, and so do the Compose healthcheck and the Dockerfile
`HEALTHCHECK`. The platform acts on a failing health check by restarting the instance or taking it out of rotation. Restarting a
healthy process because Redis or the database is down for a minute fixes nothing and turns a degraded API (the cache and the limiter
fail soft) into a down one. `GET /api/v1/health/ready` is for the things that *route traffic*: a load balancer's target group or a
Kubernetes readiness probe that should stop sending requests to an instance while its dependencies are down, and for the person who
asks "why are requests failing?". Point such a probe at `/api/v1/health/ready`; keep the platform's restart decision on liveness.

## Redis, and `CACHE_ENABLED`

The Blueprint runs the API and a Postgres database, **no Redis**, and sets `CACHE_ENABLED=false` so the API does not try to reach one on
every request. Without Redis the rate limits are counted in memory, per instance (the API logs a warning at start-up), and
`/api/v1/health/ready` answers 503 naming `redis`: that is why the platform's check is the liveness route. To use the cache and shared
limits, add a managed Redis (Render's Key Value, Upstash, ElastiCache), set `REDIS_URL` to its connection string (`rediss://` for TLS),
delete `CACHE_ENABLED` from the Blueprint, and keep the instance count and the limiter's behaviour in mind: with several instances an in-memory
limit multiplies by the number of instances, a Redis one does not.

## `/metrics` stays inside

`GET /metrics` is unauthenticated Prometheus text: every route template, status code and latency, which tells a stranger what exists and
how busy it is. **In production it is reachable only from the monitoring network.** Do not forward it from the public proxy or load
balancer (an `/metrics` rule that returns 404 to the outside), or serve the API on an internal port that Prometheus scrapes and a second,
public one. Render's public URL serves every path, so on Render either put a proxy rule in front or leave `/metrics` unscraped there.

## `ENVIRONMENT=production`

The image itself sets it (`ENV ENVIRONMENT=production` in the run stage of the `Dockerfile`), and `render.yaml` repeats it.
Without the variable the app's default is `local`, which mounts the unauthenticated routes under `/api/v1/demo/` (slow and
failing endpoints from the async lesson, not in the OpenAPI document either); in production they are not mounted and answer
404. `compose.yaml` passes `${ENVIRONMENT:-local}` to the container, so the local stack keeps them for the lessons, and a
host that starts the image without setting anything now gets production. Nothing else changes behaviour, so the setting
is a label you must not forget on other hosts, not a security feature.

## What to change for a real deployment

- **`SECRET_KEY`.** Never the fake development value from `compose.yaml` (a fresh clone starts with it so that
  `docker compose up` works, and everybody who reads this repository knows it). Anyone who has the key can mint valid tokens.
  Render generates a random one for the Blueprint; elsewhere make one with
  `python -c "import secrets; print(secrets.token_urlsafe(32))"` and keep it in the host's secret store, never in a file
  in the repository. Changing it signs every user out.
- **Trusted proxy addresses.** `scripts/start.sh` starts uvicorn with `--no-proxy-headers`: the address the rate limiter
  sees is the connection's, and `X-Forwarded-For` is ignored, so a client cannot invent addresses. Behind Render's proxy
  that connection is the proxy, so every client shares one address and one login limit. When you deploy behind a proxy you
  trust, replace the flag in `scripts/start.sh` with `--forwarded-allow-ips <the proxy's addresses>` (uvicorn then honours
  the header, but only from those addresses; take them from your host's documentation). Not `*` blindly: with `*`, anything
  that can reach the container directly, not only the proxy, can claim any address.
- **`CORS_ORIGINS`.** The exact origins of your front end, comma-separated, no `*` (the app refuses it). Leave it empty
  when no browser front end calls the API; then no CORS header is sent at all.
- **`NOTIFY_BASE_URL`.** The base URL of a real notification service, or nothing. The stand-in of lab 17 exists only in
  Compose. Without a reachable service every completed task logs failed notification attempts and goes on; the API stays up.
- **Files.** Exports and the e-mail outbox are written to the container's own disk (`/srv/exports`, `/srv/outbox`), which
  is gone when the instance is replaced. A real deployment keeps exports in object storage or on a persistent disk.
- **Database.** A paid plan with backups; the free plan is for demos.

## Other hosts

- **Fly.io:** `fly launch --image ghcr.io/<owner>/<repo>:<tag>`, set `internal_port = 8000` and an HTTP check on `/api/v1/health`
  in `fly.toml`, `fly secrets set SECRET_KEY=... DATABASE_URL=...`; run the same image, Fly Postgres or any other Postgres.
- **AWS:** the same image from ECR or ghcr.io on ECS Fargate (or App Runner) behind a load balancer whose target group health
  check is `/api/v1/health`, RDS for PostgreSQL, secrets from Secrets Manager; the load balancer is the proxy to trust.
