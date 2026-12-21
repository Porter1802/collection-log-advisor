# Execution notes: Collection Log Advisor (2026-12-21)

These notes cover building the app from the plan with subagents. The plan is `plans/2026-12-21-collection-log-advisor.md` and the spec is `specs/2026-12-21-collection-log-advisor-design.md`.

## Status

- Tasks 1–11 are complete, reviewed and pushed. A whole-branch final review found 1 Critical, 3 Important and 15 Minor issues; all 19 are fixed, and a re-review of the fixes is clean.
- Test results:

  | Suite | Result |
  |---|---|
  | Backend (pytest) | 154 passed |
  | Full-sheet parity (git-ignored fixture) | 263/263 activities within 1 s |
  | vitest | 21 passed |
  | `npm run build` | passes |
  | Playwright smoke test | 1 passed |
- Not verified:
  - The Docker image has never been built, because the build sandbox has no Docker daemon.
  - Nothing has run against live Google Sheets or TempleOSRS, because both are blocked in the sandbox.
- Task 12 is open and needs your server.

## Task 12 runbook (on your server)

1. Start the app and check the dataset loaded:
   ```bash
   docker compose up -d --build
   ```
   ```bash
   curl -s http://localhost:8000/api/dataset
   ```
   Expect `active: true`, a version of `v 1.4.2` or later, and `last_attempt.ok: true`. If it fails, the `error` text names the tab, row or header that broke.
2. Open `http://<host>:8000`, enter your RSN, and expect the sync bar to read `Synced`. Capture one real Temple response so the parser can be checked against it:
   ```bash
   curl -s "https://templeosrs.com/api/collection-log/player_collection_log.php?player=YOUR+RSN&categories=all&onlyitems=1" | head -c 600
   ```
   Also capture the error payload for a made-up RSN. Real responses are committed as fixtures only with your OK, because they contain your RSN and log.
3. Pick three activities and check their "Sheet method" times against the live sheet. They should match to the second.

## Rulings made during execution

Each ruling lists the decision, then the cost if the decision is wrong.

- **R1** `Dataset` declares its lookup index as `init=False` fields and fills them in `__post_init__`. **Cost:** a trivial refactor.
- **R2** Importer error text has the format `<tab> row <n>: <problem>` or `<tab>: missing header '<name>'`. **Cost:** test edits.
- **R3** API tests inject a mock-transport httpx client into `SyncService` instead of using global respx. **Cost:** none.
- **R4** React is pinned to 18, per spec §5. **Cost:** a version bump later.
- **R5 / R8** Commits carry the session's `Co-Authored-By` and `Claude-Session` trailer. There are no other model identifiers. **Cost:** none.
- **R6** `ActivityResult.difficulty` is `int | None`, and `ItemDetail.k` is a non-optional `float`. **Cost:** trivial.
- **R7** A drop rate K ≥ 0 is valid, and the spec was amended to say so.
  - K = 0 rows go in the exact group and count as free.
  - Random rows use p = min(1, 1/K).
  - **Cost:** small differences on 2 activities.
- **R9** `httpx2` is accepted as a dev dependency. It was checked as legitimate (the pydantic/httpx2 project), and Starlette's TestClient needs it. **Cost:** none.
- **R10** The app uses react-router 7 instead of 6, because v6 has unfixed advisories. **Cost:** none.
- **Task 7** Three one-line minors were folded into a fix round because they touched the same lines. **Cost:** none.
- **Task 10** The Settings lists are built from existing data, with no new endpoint:
  - custom rates come from activities
  - item overrides come from slots
  - orphans come from `/orphans`

  **Cost:** one extra GET endpoint later.
- **Task 11** The container command is `uv run --no-sync` with `UV_NO_SYNC=1`. The plan's plain `uv run` would install dev dependencies at start. **Cost:** none.
- **I2** There is a manual "Refresh sheet" action in Settings and in the no-dataset banner. The page polls `/api/dataset` every 5 s while no dataset is active, and all data reloads when the dataset changes. **Cost:** one extra button.
- **I3** RSN input is limited and Temple fetches are capped:
  - An RSN must normalise to 1–12 characters of `[a-z0-9 _-]`; anything else gets a 422.
  - At most 4 Temple fetches run at once.

  **Cost:** an unusual legitimate name could be rejected.
- **M2** Manual refresh and write requests are limited:
  - Manual refresh waits 300 s after a successful import, or 30 s after a failed one.
  - Every POST, PUT and DELETE needs the header `X-Requested-With: cla`.

  **Cost:** curl users must add the header, and a failing Google export can be retried every 30 s.
- **M8** The refresh schedule runs in UTC (`0 4 * * *` means 04:00 UTC). **Cost:** the refresh runs at a different local hour than you might expect.

## Parked findings (real, deferred)

- **N1** The 30 s stale-sync expiry can drop the in-flight mark of a fetch that is still running, because httpx applies its timeout per phase. The worst case is a fifth concurrent fetch or a duplicate Temple call, and the cooldown bounds both. Fix: give each mark a token and re-stamp it when `run()` starts.
- **N2** Only the normalised RSN key is capped at 12 characters; the display name is not. Fix: reject raw input over 12 characters before normalising.
- **N3** The README says refresh is limited to once per 5 minutes, but after a failed import the limit is 30 s.
- **N4** Reloading the URL of an invalid RSN that contains `.` returns a JSON 404 instead of the app.

## Deferred minors still open

The final fix wave closed several earlier minors: the ApiError 422 text, the error-type guards, the client tests, the `relativeTime` boundary, the drawer losing edits on refetch, the scheduler timezone, missing assets returning `index.html`, and the orphan reassign confirmation.

**Engine and importer**
- The sheet method applies min(1, 1/K) to neither-category rows with 0 < K < 1; the sheet uses plain 1/K. No such rows exist in v1.4.2.
- The importer has weak blank-row and sub-header tests.
- An exception mid-parse skips `wb.close`.
- `build_mini_sheet` writes by column position.
- Header matching doesn't collapse internal spaces.

**Import service**
- The default fetch branches are untested.
- The blocking `refresh()` path runs a second import.
- Prune edge cases are untested.
- A `Thread.start` failure leaves the lock held.

**Sync service**
- The DB operations in `_sync` sit outside the try block.
- `OverflowError` isn't caught.
- The failure-fallback test is weak.

**API**
- The `DatasetCache` lock covers a per-call SELECT.
- The async 503 handler does synchronous DB I/O.
- The SPA catch-all changes some 405s to 404.
- A PUT that deletes an orphan rate (both values null) returns 503 when no dataset is loaded.

**Frontend**
- "Cooling down" stays shown after a 429.
- The sync bar says "Synced never" when there is no sync time.
- The ironman toggle invalidates its queries twice.
- Rows aren't keyboard-accessible, and Esc doesn't close the drawer.
- The Settings pending state disables every button.
- Orphan reassignment is a PUT then a DELETE, so it isn't atomic.
- Orphan items show only their ID.
- The cumulative-label logic is untested.
- The home page has two inputs labelled "RSN".

**Packaging and tests**
- The image has no `HEALTHCHECK`.
- `.dockerignore` doesn't exclude `*.tsbuildinfo` or `frontend/e2e`.
- The uv image is pinned by tag, not digest.
- `UV_NO_SYNC` and `--no-sync` duplicate each other.
- The smoke test's header lookup isn't retried, and it depends on fixture values.
- Playwright doesn't reuse existing servers.
