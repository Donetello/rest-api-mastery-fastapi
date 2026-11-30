# Lesson 20: complete and validate

## Outcome

The student can prove that a finished API works, from nothing, with one command. They know what each stage of `scripts/validate.py` proves (the stack, the seed, the lab's tests, the contract against the live container, an end-to-end collection in Newman, ruff), why a failed stage must not hide the others, why the run removes everything it started however it ends, and why a security checklist is worth only the files and tests it names. They have seen one regression, a missing owner filter, caught by two independent nets while the repository's other guards held.

## Before recording

- Start folder: a copy of `labs/lab-19-caching-observability` (suggested name `task-api`; copy the folder, leave out `.venv` and `starter`). The reference end state is `labs/lab-20-complete-and-validate`; keep it open in a second window. `lab.toml` is the repository check's configuration and is not part of what you build. This lesson is mostly proving, not typing: the whole collection, the plumbing of the runner and the checklist's first six rows are already there.
- Starter files, from `labs/lab-20-complete-and-validate/starter/`, copied in before you start recording (the folder tree keeps its shape; copy the contents). Say what they are when you copy them; none is typed and none changes what the API does.
  - `e2e/task-api-e2e.postman_collection.json` and `e2e/docker.postman_environment.json`: the Newman collection (34 requests, 77 assertions: the whole journey, then the cases that must be refused) and its environment, whose `baseUrl` is `http://api:8000/api/v1`: the API by its Compose service name. Open the collection in the editor and show the first request's pre-request script (a new `run_id` every run) and one negative case; do not type any of it.
  - `scripts/validate.py`: the docstring, the imports and the plumbing: `StageFailed`, `Stage`, `run` (a command in the lab folder, its last lines on failure), `uv`, `setting` (environment, then `.env`, then the default) and `fetch`. Not in it: the runner, the Compose helper, any stage, `main`; they are typed.
  - `tests/unit/fake_stages.py`, `tests/unit/test_run_stages.py`, `tests/unit/test_validate.py`, `tests/unit/test_validate_project.py`, `tests/unit/test_validate_stack.py`: the runner's tests, written first (the project test proves a `COMPOSE_PROJECT_NAME` in your shell is never used; the stack test proves a taken port fails stage 1 and the other stages then refuse with `stack not up`). Red until: `tests/unit/test_run_stages.py` step 3 (an `ImportError` for `run_stages`), `tests/unit/test_validate_project.py` step 4 (`7 failed` before it), `tests/unit/test_validate.py` step 5 (an `ImportError` for `validate`), `tests/unit/test_validate_stack.py` step 7 (6 errors before it, `4 failed, 2 passed` after it, `2 failed, 4 passed` after step 8, green after step 9).
  - `tests/test_security_checklist.py` and `tests/test_security_claims.py`: the checklist's test (every risk once, a status, files and tests that exist) and the claims no other test makes (no request carries a URL, no response a password, short signing keys are refused, ports on loopback, a non-root image). The claims pass from the start. The checklist has `1 failed, 3 passed` until step 10, and so the whole suite has that one red test (and, after step 8, two stack tests for stages not typed yet) until then: it shows up on camera in steps 8 and 9, on purpose.
  - `SECURITY-CHECKLIST.md`: the table's header, rows API1 to API6 and the "Known limits" section.
- Typed by hand: 123 lines on camera in the walkthrough and 1 in "Break it on purpose" (124 in all). `python tools/typed_lines.py 20` counts the 123. Per step: the start script 5 (step 1), the `e2e` service 11 (2), `run_stages` 21 (3), the Compose helper, `stack_up` and `tear_down` 14 (4), `validate` 14 (5), `main` 10 (6), the port check 11 (7), `seed` and `lab_tests` 14 (8), `contract_check`, `e2e_collection` and `ruff` 19 (9), the last four rows 4 (10).
- Setup: copy `.env.example` to `.env` (PowerShell: `Copy-Item .env.example .env`; bash or zsh: `cp .env.example .env`); ports 8000, 5432, 6379 and 8100 free, or `API_PORT`, `DB_PORT`, `REDIS_PORT` and `NOTIFY_PORT` in `.env` (the helper scripts of the earlier labs read `API_PORT` from the environment only). Run `uv sync` once. Everything runs from the lab folder in one terminal; leave no server running. Pull the image beforehand so the video does not wait: `docker pull postman/newman:6.1.3-alpine` (180 MB). Each run of `scripts/validate.py` takes about a minute (the lab's tests are 39 s of it): talk over it, or cut it.
- Reset: `docker compose down -v`, `docker compose -p task-api-validate --profile e2e down -v` (the script cleans up after itself; this is for a run you killed; `VALIDATE_PROJECT_NAME` renames that project), delete the folder you recorded in, make a fresh copy of lab 19 with the starter files in place. `docker image prune` removes the images the walkthrough built.
- On screen: editor with the folder tree open (dotfiles visible), one terminal, the reference folder, lab 19's `owasp-api-top10.md` for the opening.
- Rehearse the lab once on Windows (PowerShell) with Docker running, including Break it, then run the finished lab's check: `uv run --project checks pytest checks/test_lab_20.py -v` from the repository root (about ten minutes: it starts the stack, signs in as Alice, then runs the whole of `scripts/validate.py` once more in a clean copy).
- If the take runs long: `python scripts/validate.py` runs about seven times and the last ones take a minute each. Keep steps 6 and 7 live (they stop after the stack stages) and step 8 for the red suite; show step 9's run from a pre-recorded run, since its See is a count; skip the second Newman run in step 2 that shows the 429s. Show the Break it item from a pre-recorded run, or run it live only if the take is under 30 minutes.

## Opening

- "Twenty lessons ago this was an empty folder. Today we prove it's finished, without clicking a single button."
- Show lab 19's `owasp-api-top10.md`: 6 of its 10 rows say "Not yet". Show `instructor/` and `labs/`: twenty of each. Say: "how do we know it all still works, together?"
- Order of the lesson: one command to start; the end-to-end run; a runner that reports every stage and always cleans up; the stages one by one; the checklist; then break it and count the nets.

## Concepts

- Finished means proven: one command, seven stages. Keyword: validate.
- A black box, in a container: Newman calls the API over HTTP, nothing installed. Keyword: Postman headless.
- The refusals matter as much: no token, another user's task, a bad body. Keyword: negative cases.
- A new account every run: a second run passes too. Keyword: `run_id`.
- Limits stay on: the test raises them for its own run, the defaults never move. Keyword: five a minute.
- Keep going: a failed stage must not hide the next. Keyword: one line each.
- Leave nothing behind: its own Compose project, a tear-down on every exit. Keyword: Ctrl+C.
- The contract against the live container, not against a file. Keyword: pending is empty.
- The checklist is a promise: a file and a test per row. Keyword: evidence.
- Defence in depth: one regression, several nets. Keyword: count them.

## Lab walkthrough

Start in the copied lab 19 folder with the starter files and `.env` in place, one terminal, nothing running. Imports are already at the top of `scripts/validate.py`: type the code. Each step ends with something visible. Paths and commands are the same in PowerShell and bash. Run `python scripts/validate.py` with `python` as it is on your machine (`py` on some Windows installs).

1. One command starts it, seeded (5 lines).
   - **Type:** in `scripts/start.sh`, under `alembic upgrade head`: a comment and `if [ "$SEED_DEMO_DATA" = "true" ]; then python -m app.seed; fi`; in `compose.yaml`, in the `api` service under `CORS_ORIGINS`: two comment lines and `SEED_DEMO_DATA: ${SEED_DEMO_DATA:-true}` (save).
   - **Say:** "one command to start."
   - **See:** `docker compose up -d --build --wait` ends with `api-1  Healthy`, and `uv run python -m scripts.cache_demo` prints `list   200  X-Cache: miss  remaining: 98` with `['Draft the release notes', 'Plan the next sprint', 'Review the API contract']`: Alice exists and has tasks, and nobody ran the seed. The image itself never seeds: only Compose sets the variable.
2. Newman, in a container (11 lines).
   - **Type:** in `compose.yaml`, above `notify:`: the `e2e:` service, two comment lines, `image: postman/newman:6.1.3-alpine`, `profiles: ["e2e"]`, `depends_on:` with `api:` and `condition: service_healthy`, the `command:` list (`run`, the collection, `-e`, the environment file) and `volumes:` with `- ./e2e:/e2e:ro` (save).
   - **Say:** "Postman, without Postman."
   - **See:** `docker compose --profile e2e run --rm e2e` ends with Newman's table: `requests 34 executed, 0 failed`, `assertions 77 executed, 0 failed`. Run it again at once: failures, `expected response to have status code 200 but got 429`: the collection signs in four times and the login limit is five a minute. Say that the validate script will raise the limit for its own run and no default will move. Then `docker compose down -v`, so the next steps own the ports.
3. The runner (21 lines).
   - **Type:** at the end of `scripts/validate.py`: `def run_stages(stages: list[Stage]) -> list[str]:` with its docstring, `failed = []`, `for stage in stages:`, `started = time.monotonic()`, `reason = ""`, a `try:` around `stage.run()`, `except StageFailed as error:` setting `reason = str(error)`, `except KeyboardInterrupt:` printing the `FAIL` line with `(interrupted)` and `raise`, `except Exception as error:` setting `reason` to the exception's name and message, `seconds = round(time.monotonic() - started)`, the `print` of a `PASS` or `FAIL` line with the stage name and the seconds, and `if reason:` appending to `failed` and printing the reason indented; `return failed` (save).
   - **Say:** "every stage reports."
   - **See:** `uv run pytest tests/unit/test_run_stages.py --no-cov -q` goes from an `ImportError` for `run_stages` to `5 passed`: one line per stage, a failure does not stop the next, a crash is that stage's failure.
4. Its own project (14 lines).
   - **Type:** above `run_stages`: a comment (an empty or blank variable must not fall back to the folder name) and `PROJECT = os.environ.get("VALIDATE_PROJECT_NAME", "").strip() or "task-api-validate"` (never the `COMPOSE_PROJECT_NAME` of your shell: it names the stack you develop in), a comment and `LIMITS = {"RATE_LIMIT_LOGIN": "100", "RATE_LIMIT_API": "1000"}`, `def compose(*arguments: str) -> str:` with its docstring, a comment, `env = {name: value for name, value in os.environ.items() if name != "COMPOSE_PROJECT_NAME"}` and `return run(["docker", "compose", "-p", PROJECT, *arguments], env={**env, **LIMITS})`, `def stack_up() -> None:` with `compose("up", "-d", "--build", "--wait")` and its comment, `def tear_down() -> None:` with a comment and `compose("--profile", "e2e", "down", "--volumes", "--remove-orphans")` (save).
   - **Say:** "its own project."
   - **See:** `uv run pytest tests/unit/test_validate_project.py --no-cov -q` goes from `7 failed` to `7 passed`: an empty, blank or padded `VALIDATE_PROJECT_NAME` never reaches Docker, and every command names `-p task-api-validate` and carries no `COMPOSE_PROJECT_NAME`, even with one exported.
5. Always tear down (14 lines).
   - **Type:** at the end of the file: `def validate(stages: list[Stage], teardown: Stage) -> int:` with its docstring, `failed` and `interrupted`, a `try:` running `run_stages(stages)`, `except KeyboardInterrupt:` setting `interrupted` and printing a line, `failed += run_stages([teardown])` after it, `if interrupted: return 130`, the line `N of M stages passed`, and `return 1 if failed else 0` (save).
   - **Say:** "always tear down."
   - **See:** `uv run pytest tests/unit/test_validate.py --no-cov -q` goes from an `ImportError` for `validate` to `6 passed`: the exit code is 0 only when everything passed, and the tear-down runs after a pass, a failure, a crash and a Ctrl+C.
6. Up, then gone (10 lines).
   - **Type:** at the end of the file: `stop_like_ctrl_c` (a stop signal is Ctrl+C too), `def main() -> int:` with `signal.signal(signal.SIGTERM, stop_like_ctrl_c)`, `stages = [` with one `Stage("stack up and healthy", stack_up),` and `]`, `return validate(stages, Stage("tear down", tear_down))`, and the `if __name__ == "__main__":` block with `sys.exit(main())` (save).
   - **Say:** "up, then gone."
   - **See:** `python scripts/validate.py` prints `PASS  stack up and healthy  (10s)`, `PASS  tear down  (2s)` and `2 of 2 stages passed`; `docker compose -p task-api-validate ps -a` lists nothing: containers, network and volumes of its own project are gone, and the project you develop in was never touched.
7. Never somebody else's stack (11 lines).
   - **Type:** under `LIMITS`: `STACK = {"up": False}` with a comment and `PORTS = {...}` (`API_PORT` 8000, `DB_PORT` 5432, `REDIS_PORT` 6379, `NOTIFY_PORT` 8100); in place of `stack_up`: `def require_stack() -> None:` with `if not STACK["up"]:` raising `StageFailed("stack not up")` and a comment, and `def stack_up() -> None:` with `for name, default in PORTS.items():`, `port = int(setting(name, default))`, `with socket.socket() as probe:`, `if probe.connect_ex(("127.0.0.1", port)) == 0:` with a comment, `raise StageFailed(f"port {port} ({name}) is already in use")`, then the `compose("up", ...)` line and `STACK["up"] = True` (save).
   - **Say:** "not somebody else's."
   - **See:** `docker compose up -d --wait redis`, then `python scripts/validate.py` prints `FAIL  stack up and healthy`, under it `port 6379 (REDIS_PORT) is already in use` (your number if `.env` changes it), then `PASS  tear down` and `1 of 2 stages passed`: nothing was built, and nothing of yours was touched. `docker compose down -v` and the same command prints `2 of 2 stages passed` again. `uv run pytest tests/unit/test_validate_stack.py --no-cov -q` goes from 6 errors to `4 failed, 2 passed`: the four are the stages typed next.
8. The seed, and the lab's own tests (14 lines).
   - **Type:** above `run_stages`: `def seed() -> None:` with `require_stack()` and `compose("exec", "-T", "api", "python", "-m", "app.seed")` and its comment, `email, password = SEEDED_USER`, `tokens = json.loads(fetch("api/v1/auth/login", {...}))` with the form fields, and `raise StageFailed(...)` when there is no `access_token`; `def lab_tests() -> None:` with its two comment lines, `require_stack()` and `uv("run", "pytest", "-q", "--cov-report=")`; in `main`'s list, after the first entry: `Stage("seed", seed),` and `Stage("lab test suite", lab_tests),` (save).
   - **Say:** "the lab's own tests."
   - **See:** `python scripts/validate.py` prints `PASS  stack up and healthy`, `PASS  seed  (2s)`, `FAIL  lab test suite  (52s)`, indented under it `FAILED tests/test_security_checklist.py::test_all_ten_risks_are_listed_once_in_order` (the checklist's missing rows) and two `FAILED tests/unit/test_validate_stack.py` lines for `[contract_check]` and `[e2e_collection]` (stages not typed yet), `3 failed, 272 passed`, then `PASS  tear down` and `3 of 4 stages passed`. Say that the failed stage did not stop the clean-up. `echo $?` in bash prints `1`; in PowerShell `$LASTEXITCODE` does.
9. Contract, journey, style (19 lines).
   - **Type:** above `run_stages`: `def contract_check() -> None:` with `require_stack()` and a `tempfile.TemporaryDirectory()`, `document = Path(folder) / "openapi.json"`, `document.write_bytes(fetch("openapi.json"))` with its comment, `checker = ["python", "-m", "scripts.contract_check"]`, `report = uv("run", *checker, "contract/openapi.yaml", str(document))`, and an `if any(line.startswith("pending") ...)` raising `StageFailed`; `def e2e_collection() -> None:` with `require_stack()`, its comment and `compose("--profile", "e2e", "run", "--rm", "e2e")`; `def ruff() -> None:` with the two `uv("run", "ruff", ...)` calls (`check .` and `format --check .`); in `main`'s list, after the lab suite: `Stage("contract check", contract_check),`, `Stage("e2e collection", e2e_collection),` and `Stage("ruff", ruff),` (save).
   - **Say:** "the contract, the journey, the style."
   - **See:** `python scripts/validate.py` prints `PASS  contract check  (0s)`, `PASS  e2e collection  (12s)`, `PASS  ruff  (0s)` and `6 of 7 stages passed`; only the lab suite is still red, now with just the checklist: `1 failed, 274 passed`. Say what each proves: the contract came from the running container, Newman's 77 assertions ran against the same container, and the e2e run signed in four times without tripping the limit because of `LIMITS`.
10. Evidence for every row (4 lines).
   - **Type:** in `SECURITY-CHECKLIST.md`, under the API6 row, the four rows `API7:2023 Server Side Request Forgery` (Not applicable), `API8:2023 Security Misconfiguration`, `API9:2023 Improper Inventory Management` and `API10:2023 Unsafe Consumption of APIs`, each on one line: status, the files that close it in backticks, the test ids in backticks, and how; then delete `owasp-api-top10.md` (the checklist replaces it) (save).
   - **Say:** "a row without a test is a wish."
   - **See:** `uv run pytest tests/test_security_checklist.py --no-cov -q` goes from `1 failed, 3 passed` to `4 passed`, and `python scripts/validate.py` prints seven `PASS` lines and `7 of 7 stages passed` in about a minute: the whole system, proven, and nothing left running.

## Break it on purpose

- Remove the owner filter (1 line). In `app/repositories/tasks.py`, in `TaskRepository.get`, delete `, Task.owner_id == self.owner_id` so the line reads `statement = select(Task).where(Task.id == task_id)`. The list query keeps its filter, and so does `delete`'s SQL. Run `python scripts/validate.py` (the image is rebuilt). Say: "count the nets."
  - **See:** `5 of 7 stages passed`. `FAIL  lab test suite`: `3 failed, 272 passed`, naming `test_user_cannot_read_another_users_task`, `test_user_cannot_change_or_delete_another_users_task` and `test_one_users_cached_page_is_never_served_to_another`. `FAIL  e2e collection`: four failed assertions, in "Another user's task: read it" (a 200 where a 404 belongs, not a problem document) and "Another user's task: delete it" (a 204 where a 404 belongs). `PASS` for the stack, the seed, the contract (nothing about it changed), ruff and the tear-down. Two independent nets caught it, one that knows the code and one that only speaks HTTP. Say what held: the other user's PATCH was still a 404 (the e2e request "change it" passed) because writes are also guarded by `refuse_foreign` in the repository, and the delete removed nothing because its own SQL names the owner, so the first user's task was untouched ("First user's task is untouched" passed): the regression leaked a read and gave two wrong statuses, and no more. Undo the edit (Ctrl+Z) and run the command again: `7 of 7 stages passed`.

## Recap and next lesson

- Proof is a command: seven stages, one line each, exit code 0 only when all pass, and everything it started removed.
- Nets overlap on purpose: unit tests, an HTTP journey in a container, the contract on the live API, a checklist that names its evidence; and the repository guards the writes a second time.
- The whole course in seven phrases: REST, HTTP and a contract before code (lessons 1 to 3); structure, async requests and validated data (4 to 6); a real database, transactions and migrations (7 to 9); one error format, tokens, ownership, pages and limits (10 to 13); background work and tests (14 and 15); documentation and other people's APIs (16 and 17); containers, a cache, logs and a proof (18 to 20).
- Next: nothing. It is finished: `python scripts/validate.py` says so, and `SECURITY-CHECKLIST.md` lists what is left to whoever runs it.

## Timing

- Opening: 2 min
- Concepts: 4 min
- Lab walkthrough: 17 min
- Break it on purpose: 5 min
- Recap and next lesson: 2 min
