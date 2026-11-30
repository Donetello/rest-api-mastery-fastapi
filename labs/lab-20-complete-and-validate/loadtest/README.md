# Load test: the task list, before and after the cache

k6 runs in a container (`grafana/k6`, pinned in `compose.yaml` as the service `loadtest`), so nothing is installed on your machine. The
script (`tasks.js`) signs in **once** as a seeded user (`bulk@example.com`, who has 5000 tasks), then 20 virtual users ask for
`GET /api/v1/tasks?limit=100` for 20 seconds. It also reports `cache_hits`: the share of answers with `X-Cache: hit`.

**The API's own rate limit would throttle this test** (100 requests a minute per user, then 429). For these runs `RATE_LIMIT_API` is
raised to 1000000 through the environment, by `loadtest.env`. Do not leave it like that: the last command below puts the defaults back.

Every command works unchanged in PowerShell and bash. Run them from the lab folder, with the stack and its settings file in place
(`.env` copied from `.env.example`).

## 1. The data

```
docker compose up -d --build --wait
docker compose exec api python -m app.seed
docker compose exec api python -m app.seed --bulk 5000
```

## 2. Before: the cache is off

`cache-off.env` sets `CACHE_ENABLED=false`, so every read goes to the database. `--env-file .env` comes first because Compose stops reading
`.env` by itself as soon as it is given any `--env-file`.

```
docker compose --env-file .env --env-file loadtest/loadtest.env --env-file loadtest/cache-off.env up -d --wait api
docker compose run --rm --no-deps loadtest
```

(`--no-deps`: do not touch the API that is running. The first `docker compose run` pulls the k6 image, about 75 MB.)

## 3. After: the cache is on

```
docker compose --env-file .env --env-file loadtest/loadtest.env up -d --wait api
docker compose run --rm --no-deps loadtest
```

The first request is a miss and fills the cache; the other thousands are hits.

## 4. Put the defaults back

```
docker compose up -d --wait api
```

## What was measured

On the machine that built this lab (Docker Desktop on Windows, one API process, `limit=100` of 5000 tasks), two runs each:

| | requests a second | average | median | 95th percentile | cache hits |
|---|---|---|---|---|---|
| before (cache off) | 234 and 227 | 85 and 88 ms | 82 and 84 ms | 113 and 118 ms | 0% |
| after (cache on) | 402 and 401 | 49 and 50 ms | 48 and 48 ms | 60 and 61 ms | 99.97% and 100% |

About 1.7 times the requests a second and 1.7 times faster. Read it aloud as: **the database half of the work is gone**. What is left is
what a hit still has to do: check the token and read the user's row (one query), count the request in Redis, and send 24 kB of JSON. Your
numbers will be different; the cache-on run should be clearly better than the cache-off one, and every answer in both runs must be a 200 (k6 fails
the run otherwise).
