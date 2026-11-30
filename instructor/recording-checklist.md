# Recording checklist

Run through this before pressing record, for every lesson.

## Screen

- [ ] Editor and terminal font at least 18 pt.
- [ ] Capture at 1920×1080.
- [ ] Notifications off (Windows Focus / Do not disturb, chat apps closed).
- [ ] Browser profile with no extensions.
- [ ] Postman signed out of personal workspaces.

## Clean state

- [ ] Docker Desktop running.
- [ ] `docker compose down -v` run in the start folder (labs 7 onwards), so the database starts empty.
- [ ] Ports are free. If 5432 is taken on the recording machine (another PostgreSQL, another container), set `DB_PORT` in the lab's
  `.env` (for example `DB_PORT=15432`); do the same for any other clashing port (`API_PORT`, `REDIS_PORT`, `NOTIFY_PORT`). Compose
  and the app both read it from `.env`. Do it in each lab's `.env`, since every lab folder has its own.

## Rehearsal

- [ ] Lab rehearsed once on this Windows machine, start to finish, before recording.

## Known gaps to settle before recording

- **Lab 18's demo steps were never run during the build.** The demo repository, the pipeline and the image registry steps need the
  instructor's own GitHub account, so the repository course never created, pushed or published anything. The image tag line in
  the workflow (`type=sha,prefix=,format=long`) is therefore confirmed for the first time at the first on-camera pipeline run. Do a
  dry run in a private demo repository before recording, and delete it afterwards.
- **`/metrics` and `/docs` are public** on the documented Render deployment: Render's URL serves every path, and nothing in the
  Blueprint puts a proxy rule in front (`labs/lab-20-complete-and-validate/deploy/README.md`). Do not show a deployment you care about on camera without that in mind.
- **Test counts in the run-sheets are observed values.** The pass and fail counts a run-sheet quotes were read from real runs;
  they drift if the code changes. After any code change, run the lab once and update the numbers.
- **Hosts are `127.0.0.1` from lab 7 on.** The database default (lab 7) and the notification default (lab 17) say `127.0.0.1`, and lab 19
  adds the Redis URL the same way: Windows resolves `localhost` to `::1` first, and a new connection then waits about two seconds
  (measured with asyncpg: 2.06 s with `localhost`, 0.01 s with `127.0.0.1`). `localhost` is left only where a browser or a front end
  names the API's address: the example CORS origins in `.env.example` and the Postman `baseUrl`. If you type a host on camera, type `127.0.0.1`.
