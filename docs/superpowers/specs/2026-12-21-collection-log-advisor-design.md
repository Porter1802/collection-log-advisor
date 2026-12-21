# Collection Log Advisor: design

Date: 2026-12-21
Status: awaiting approval

## 1. Intent

Build a self-hosted web app that does what **Log Adviser** does. Log Adviser is Main Mukkor's Google Sheet ("Collection Log Adviser", v1.4.2 at the time of writing, sheet ID `1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE`). It ranks Old School RuneScape activities by expected time to the player's next collection log slot, and shows the fastest and easiest slot for each activity.

Today each player has to make a fresh copy of the sheet for every release and then wire up the TempleOSRS import. The app removes both chores:

- **Reference data:** activities, rates, drop rates, flags, slots and difficulties are read from the **live sheet**, so Mukkor's updates arrive automatically.
- **Player logs:** fetched from **TempleOSRS** for each RSN, with the last good copy cached for when Temple fails.
- **Users:** a small, trusted group shares one instance on a private network.

v1 matches the sheet **in intent**. Where the sheet's formulas contradict what a column is meant to show, the app does what the column is meant to show (section 7.4).

## 2. Goals, non-goals and anti-goals

**Goals**
- Per RSN, every output the sheet has:
  - the activity table: time to next slot, fastest slot, easiest slot, slots left/total, % complete, difficulty, tags
  - the log slot list
  - difficulty stats, individual and cumulative
- A browse mode with no RSN, equivalent to the sheet's "beginner" use (nothing completed).
- Every input the sheet lets a user change, per RSN:
  - the Ironman rates toggle
  - per-item "treat as obtained" overrides
  - per-activity completions/hr and extra time to first completion
- A more accurate time calculation (section 7.2), with the sheet's original method shown alongside for comparison.
- Automatic refresh from the live sheet. A bad import never replaces good data.
- Fallback to the last successfully fetched log when Temple is unavailable, with the fallback shown in the UI.

**Non-goals (v1)**
- Logins, accounts or per-user privacy. Anyone on the instance can view and edit any RSN's settings. This is accepted.
- Progress history over time, comparisons between RSNs, and leaderboards.
- Editing Mukkor's reference data globally. Users only override it per RSN.
- Exposure to the public internet. There is no TLS or auth hardening.
- Mobile apps. The web UI only needs to be usable on a phone, not optimised for one.

**Anti-goals** (count as failure even if everything else works)
- Showing confidently wrong numbers because a sheet import half-worked.
- Losing a user's overrides or custom rates when Mukkor publishes an update.
- Hammering TempleOSRS or Google, for example by polling every RSN in the background.
- Silently showing a stale log as if it were current.

## 3. Constraints

- **Mukkor owns the sheet layout.** Tabs, headers and row order can change between releases. The importer must find data by tab name and header text, never by column letter, and must validate before accepting anything.
- **The sheet must stay link-viewable** for the unauthenticated export to work. If it ever stops being viewable, importing fails safely (section 6.3). Authenticated access is out of scope for v1.
- **TempleOSRS publishes no rate limits.** Fetch only on demand, with a per-RSN cooldown.
- **The build/CI sandbox cannot reach `docs.google.com` or `templeosrs.com`.** All tests use fixtures. The first live calls happen when the user runs the app.
- **This repository is public.** Mukkor's full sheet must not be committed. Commit only small hand-made fixtures (section 10).
- **Attribution:** the UI footer credits "Data: Log Adviser by Main Mukkor, <version>" and links to the sheet.

## 4. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | FastAPI + server-rendered Jinja/HTMX, SQLite, one container | All Python and the least code, but a plainer UI |
| **B (chosen)** | **FastAPI JSON API + React SPA, SQLite, one container** | The richest table UI. Costs a second language and a frontend build |
| C | Streamlit | Quickest first screen, but per-RSN URLs, state and the scheduler all fight the framework, and it is hard to test |

The user chose **B**.

The builder's calls, recorded as such:
- **Frontend:** React + TypeScript + Vite, TanStack Table, TanStack Query.
- **Storage:** SQLite.
- **Packaging:** a single Docker image in which FastAPI serves `/api/*` and the built SPA.

## 5. Architecture

```
Browser (React SPA)
   │  JSON over /api
FastAPI app ── calc engine (pure Python, no I/O)
   │  ├─ sheet importer ──► docs.google.com  (xlsx export, scheduled + manual)
   │  └─ temple client  ──► templeosrs.com   (on demand, per RSN)
SQLite (/data/app.db)
```

**Backend stack:**
- Python 3.12, FastAPI, Pydantic v2
- SQLAlchemy 2 with Alembic migrations
- httpx for HTTP
- openpyxl for reading the sheet
- APScheduler, run in-process, for the daily sheet refresh

**Frontend stack:** React 18, TypeScript, Vite, TanStack Table, TanStack Query, React Router.

**Packaging:**
- A multi-stage Dockerfile: a Node stage builds the SPA, then a Python stage runs uvicorn and serves the built files.
- `docker-compose.yml` with one service, a `./data:/data` volume and port 8000.

**Configuration** (environment variables, with defaults):

| Variable | Default |
|---|---|
| `SHEET_ID` | the ID above |
| `SHEET_REFRESH_CRON` | `0 4 * * *` |
| `TEMPLE_CACHE_MINUTES` | 15 |
| `TEMPLE_COOLDOWN_SECONDS` | 60 |
| `DATABASE_PATH` | `/data/app.db` |
| `DATASET_KEEP` | 5 |

**Repository layout:**
- `backend/` (package `cla`): `engine/`, `importer/`, `temple/`, `api/`, `db/`, `tests/`
- `frontend/`
- `docker/`
- `docs/`

## 6. Sheet import

### 6.1 Fetch
- **Request:** `GET https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx`. One request returns every tab, with Google's computed values cached in the file.
- **Parsing:** read it with `openpyxl` (`data_only=True`).
- **Why not CSV:**
  - Per-tab CSV export needs each tab's gid.
  - `gviz` CSV drops values when a column mixes types.

### 6.2 What is read
Tabs and columns are located by **name**. Header matching is case-insensitive and trims whitespace.

| Tab | Header row | Columns used |
|---|---|---|
| Activity details | 1 | Index, Activity name, Completions/hr (main), Completions/hr (iron), Extra time to first completion (hours), Tags (comma-separated), Notes, Verification source |
| Activity map | 1 | Activity index, Item ID, Requires previous, Exact, Independent, Drop rate (attempts) |
| List of log slots | 1 (row 2 is a sub-header and is skipped) | Item ID, Slot name, Slot Difficulty |
| Change log and credits | — | A2 = version string (e.g. `v 1.4.2`), B2 = release date |

**Row order matters:**
- Keep the **source row order** of Activity map as `seq`. "Requires previous" chains depend on it.
- Activity map rows are grouped by activity index. Rows of one activity are contiguous in the sheet today, but the importer must not rely on that. It sorts stably by (activity index, source row).

**Everything else is ignored:**
- the computed columns (List of activities, Difficulty stats, Activity map columns B, D, E, F, H, L–O)
- the Notes tab and the API import tab

**Known data facts:**

| Item | Count |
|---|---|
| Activities | 263 |
| Activity map rows | 2,575 |
| Slots | 1,738 |
| "Requires previous" rows | 127 |
| Exact rows | 369 |
| Independent rows | 321 |
| (activity, item) pairs that appear twice | 10 (e.g. Forestry golden pheasant egg as both "neither" 1/81000 and exact+independent 75000) |
| Items with no activity | 2 (Barronite mace, Champion's cape) |

### 6.3 Validation (all checks must pass, or the import is rejected)
1. All three data tabs exist, and every required header is found.
2. Types:
   - Item IDs and activity indexes are positive integers.
   - Drop rate is a number ≥ 0. The live sheet has exact rows with fractional K (0.2–0.9), and free tier rows with K = 0.
   - Flags are booleans.
   - Completions/hr is a non-negative number or blank. Blank means "no rate".
   - Extra hours is a non-negative number, with blank read as 0.
   - Difficulty is an integer from 1 to 10.
3. Referential integrity:
   - Every Activity map item ID exists in List of log slots.
   - Every Activity map activity index exists in Activity details.
   - Activity names are unique.
4. Size sanity: each table has at least 90% of the rows of the currently active dataset. This guards against truncated exports. A first import has no previous dataset, so it only needs non-zero counts.

**Observed in the v1.4.2 export:**
- All rate, extra-hours and drop-rate cells are numeric.
- All flags are booleans.
- No Ironman rate is blank.

**Accepting legitimate changes:** if Mukkor renames a header or tab, the import is rejected. The app stays on the previous dataset with a banner until the header-alias table in the importer is updated. This is a code change, not a UI action, and it is accepted for v1 *(builder's call)*. Each rejection reason names the exact tab and header or row that failed.

**On failure:**
- Record an `import_attempt` with the reason.
- Keep the current active dataset.
- The UI shows a warning banner with the reason and the time of the attempt.

**On success:**
- Compute a content hash over the parsed data.
- If it equals the active dataset's hash, only record the attempt.
- Otherwise store a new dataset version, make it active, and prune to `DATASET_KEEP` versions.

### 6.4 When
- Once at startup if no dataset exists.
- On `SHEET_REFRESH_CRON`.
- On demand via `POST /api/dataset/refresh`.
- Only one refresh runs at a time. A second request while one is running returns the running attempt's status.

## 7. Calculation engine

This is a pure module, `cla.engine`. It takes:
- the active dataset
- the completed item set
- the Ironman flag
- per-activity rate overrides

It returns plain data objects. It has no database or HTTP access, so it can be unit-tested in isolation.

### 7.1 Per-activity setup
- **`cph` (completions/hr):** the RSN's override if set, otherwise the iron or main value depending on the Ironman flag. If the iron value is blank, fall back to the main value *(builder's call; this doesn't happen in v1.4.2)*.
- **`extra`:** the override if set, otherwise the sheet's extra hours.
- **`started`:** true if any item of this activity is completed, whether from Temple or an override.
- **No rate:** if `cph` is blank or 0, the activity has no time (shown as "—") and sorts last.
- **Completed:** `completed(item)` is true if the item ID is in the Temple log or overridden by this RSN. Temple's `item.id` is the same ID space as the sheet's "Item ID": the sheet matches them directly with no translation (`COUNTIF('API import'!A:A, slot item ID)`), so no mapping table is needed.
- **Map rows:** an activity's rows, in `seq` order, are `r1..rn`. Each row is active or not:
  - `active(r_i) = not completed(r_i) and (not requires_previous(r_i) or completed(r_{i-1}))`.
  - `r_{i-1}` is the previous row **of the same activity**.
  - A first row marked "requires previous" is treated as not requiring it.
- **Categories:** each active row has exactly one, from its flags:
  - **neither:** random, on the activity's shared unique table. Probability per attempt is `1/K`.
  - **independent:** random, on its own roll. Probability per attempt is `1/K`.
  - **exact:** needs a fixed K completions, on a shared track.
  - **E&I:** needs a fixed K completions, on its own track.
  - K is "Drop rate (attempts)". In a tier chain, K is the *extra* completions after the previous tier.
  - **K = 0 rows** (free once active; e.g. Graceful pieces after the first) count as available immediately, whatever their flags. Both methods put them in the exact group with K = 0. For random rows the per-attempt probability is `min(1, 1/K)`.

### 7.2 Time to next slot: improved method (primary)
- **Per-attempt chance of any new random slot:**
  - `P = 1 − (1 − Σ_neither 1/K) × Π_independent (1 − 1/K)`
  - Neither-items are mutually exclusive on the shared table, so their probabilities add. Independent items roll separately.
  - Clamp `Σ_neither` to at most 1.
- **Extra time:** `extra_eff = 0 if started else extra`. This is a one-off cost before the first completion. Having any slot from the activity means it has been paid. (User decision.)
- **Random time:** `t_rand = (1/P) / cph + extra_eff`, if any random rows are active.
- **Exact time:** `t_exact = min(K over active exact and E&I rows) / cph + extra_eff`.
- **Result:** `time_next = min(t_rand, t_exact)`.
  - If there are no active rows and no uncompleted items, the activity is **Done**.
  - If there are uncompleted items but no rate, there is no time.
- **Fastest slot:** the item behind whichever term won.
  - If `t_exact` won: the active exact or E&I row with the smallest K.
  - If `t_rand` won: the active random row with the smallest K, i.e. the highest per-attempt chance.
  - Ties go to the lowest item ID.
  - If the two times are exactly equal, prefer exact.
- **Worked example: Abyssal Sire (on task), main, nothing completed, cph 50:**
  - Neither sum ≈ 1/98.5. Unsired is independent at 1/100.
  - P ≈ 0.02005, so about 49.9 kills, giving a time of about 1:00:00.
  - The sheet method gives 1:58:13.

### 7.3 Sheet method (comparison)
This reproduces the sheet exactly, using the same active set as 7.1:
- `E_neither = 1 / Σ_neither(1/K)`.
- `E_indep`, `E_exact` and `E_EI` are each the minimum K over active rows of that category.
- Each available category's time is `E / cph + extra`. As in the sheet, `extra` is always added, even when the activity is started.
- `time_next_sheet` is the minimum of those times.

**Parity requirement:** using the full sheet with nothing completed and main rates, `time_next_sheet` equals the sheet's "List of activities" column O to the second for every activity.

### 7.4 Other outputs (sheet columns, fixed to match intent)

| Output | Definition | Difference from sheet |
|---|---|---|
| Slots total | distinct item IDs in the activity | same |
| Slots left | distinct uncompleted item IDs | same |
| % complete | `1 − left/total` | same |
| Difficulty | min difficulty over **active** rows; "—" if none | sheet uses all uncompleted rows, which can point at locked items |
| Easiest slot | lowest item ID among active rows with that difficulty | sheet could show "-" when the easiest uncompleted item is locked |
| Fastest slot | per 7.2 | sheet picked the smallest raw K across all categories, which could disagree with the time shown |
| Tags, notes, source | from Activity details | same |

**Global outputs:**
- completed/total over all slots
- difficulty stats for 1–10: count, completed and % per difficulty, plus cumulative (1..d)
- bar colours as in the sheet: <25% `#e40303`, <75% `#f88600`, <100% `#ffed00`, 100% `#00c600`

**Activity detail** lists every map row for the activity with:
- item name and ID
- category and K
- difficulty
- state: completed, active or locked
- per-item probability or count

It also shows both times and the custom rate inputs.

## 8. TempleOSRS

**Request:**
`GET https://templeosrs.com/api/collection-log/player_collection_log.php?player={rsn with spaces→+}&categories=all&onlyitems=1`
- Send a generic User-Agent: `collection-log-advisor (self-hosted)`.
- Timeout: 15 s.

**Success:** HTTP 200 and the JSON has `data.items` as a list.
- The completed set is `{item.id}`.
- Store `data.total_collections_finished`, and store `count` per item.

**Failure:**
- network error or timeout
- non-200 status
- invalid JSON
- missing `data.items`
- a Temple error payload, such as player not found or no log synced

Record the error text on the profile and **do not touch the cached log**.

**Cache:**
- Each RSN keeps exactly one last-good log: fetched time, total, and items with counts.
- History is a non-goal.

**When to fetch:**
- When an RSN page is opened and the cached log is older than `TEMPLE_CACHE_MINUTES`, or there is none.
- When the user presses **Sync now**.
- Never in the background for all RSNs.
- Per-RSN cooldown: no fetch within `TEMPLE_COOLDOWN_SECONDS` of the previous attempt. During the cooldown, return the cached state.
- The API responds with the cached state immediately while a fetch runs. TanStack Query refetches when the sync finishes.

**What the UI shows:**

| State | Display |
|---|---|
| Fresh | "Synced 2 min ago" |
| Fallback | "Showing log from 3 days ago — Temple unavailable: <reason>" (warning style) |
| Never synced | "No log available — <reason>". Only overrides count as completed. |

**Help text:** the Temple-not-found message links to the sheet's own setup steps: create the Temple profile, install the RuneLite plugin, press "Temple sync".

## 9. Profiles and per-RSN settings

**RSN key:**
- Lowercase, trimmed, with `_` and `-` treated as spaces and runs of spaces collapsed.
- Store the display name as last entered.
- A profile is created on first lookup.

**Settings per RSN:**
- `is_ironman` (default false)
- **Item overrides:** a set of item IDs, keyed by item ID. Game item IDs are stable across sheet versions.
- **Rate overrides:** keyed by **activity name**, not index, because indexes shift when Mukkor inserts activities. Each override has `cph` and/or `extra_hours`, and each is nullable, meaning "use the sheet value".

**Orphans:**
- A rate override whose activity name no longer exists in the active dataset is **orphaned**.
- An item override whose item ID no longer exists is orphaned too.
- Orphans are kept and listed on the RSN settings page, with the option to re-assign them to an activity or delete them.
- Orphans never silently disappear.

**Browse mode (no RSN):**
- Empty completed set, no overrides.
- The Ironman toggle is a query parameter.
- Read-only.

## 10. Data model (SQLite)

| Table | Columns |
|---|---|
| `dataset` | id, sheet_version, sheet_date, fetched_at, content_hash, is_active |
| `activity` | dataset_id, idx, name, cph_main, cph_iron, extra_hours, tags (JSON list), notes, source |
| `activity_item` | dataset_id, activity_idx, seq, item_id, requires_previous, exact, independent, drop_rate |
| `slot` | dataset_id, item_id, name, difficulty |
| `import_attempt` | id, started_at, finished_at, ok, error, dataset_id (nullable) |
| `profile` | rsn_key (PK), display_name, is_ironman, created_at, last_viewed_at, last_sync_attempt_at, last_sync_error |
| `player_log` | rsn_key (PK), fetched_at, total_finished, items (JSON `{id: count}`) |
| `item_override` | rsn_key, item_id (PK pair) |
| `rate_override` | rsn_key, activity_name, cph (nullable), extra_hours (nullable) (PK pair on rsn_key, activity_name) |

**Computation:**
- The engine runs per request against the in-memory active dataset.
- The dataset is loaded once and reloaded when the active dataset changes.
- At about 2,600 rows this takes milliseconds, so no results are cached.

## 11. API

All endpoints are JSON under `/api`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/dataset` | active version, fetched_at, last attempt (ok/error) |
| POST | `/dataset/refresh` | trigger an import; returns the attempt |
| GET | `/rsns` | known RSNs, most recently viewed first |
| GET | `/activities?ironman=` | browse mode |
| GET | `/rsn/{rsn}` | profile + sync status (creates the profile; may start a sync per §8) |
| POST | `/rsn/{rsn}/sync` | sync now (subject to cooldown) |
| GET | `/rsn/{rsn}/activities` | computed activity rows (both methods' times) |
| GET | `/rsn/{rsn}/activities/{name}` | activity detail |
| GET | `/rsn/{rsn}/slots` | all slots: name, difficulty, completed, source (temple/override), activity count |
| GET | `/rsn/{rsn}/stats` | overall + difficulty stats |
| PUT | `/rsn/{rsn}/settings` | `{is_ironman}` |
| PUT/DELETE | `/rsn/{rsn}/overrides/{item_id}` | item override |
| PUT/DELETE | `/rsn/{rsn}/rates/{activity_name}` | rate override |
| GET | `/rsn/{rsn}/orphans` | orphaned overrides |

## 12. Frontend

**Global:** a header with the RSN switcher and a dataset banner, shown if the last import failed or the data is older than 7 days.

**Home**
- RSN input
- recent RSNs
- "Browse without an RSN"
- dataset version

**Activities** (`/rsn/:rsn`, default view)
- **Sync bar:** status (section 8), Sync now, Ironman toggle.
- **Table columns:** activity, time to next slot, sheet-method time (muted, toggleable column), fastest slot, easiest slot, difficulty, slots left/total, % complete, tags.
- **Sorting:** any column. Default is time to next slot, ascending; Done and no-time rows sort last.
- **Filters:**
  - tag chips, each cycling between include, exclude and off
  - text search
  - difficulty range
  - hide Done
- **Row click:** opens a detail drawer (section 7.4) with editable cph and extra time. A custom value shows a "custom" marker and a reset button.

**Log slots** (`/rsn/:rsn/slots`)
- **Table columns:** slot, difficulty, completed, source, override checkbox, activity count.
- **Filters:** search, difficulty, and completed / not completed.

**Stats** (`/rsn/:rsn/stats`): overall progress, plus difficulty bars (individual and cumulative) in the sheet's colours.

**Settings** (`/rsn/:rsn/settings`): lists of custom rates and overrides, plus orphans with re-assign or delete.

**Footer:** attribution (section 3).

## 13. Testing

**Engine unit tests:**
- hand-worked cases: Sire (neither + independent), the LMS cape chain (exact + requires previous), the Forestry duplicate item, an activity with no rate, an activity that is all done, a locked easiest item, and extra time dropped once started (improved method) but kept (sheet method)
- both methods
- the fastest and easiest slot rules and tie-breaks

**Parity test:**
- Compares `time_next_sheet` for all 263 activities against column O of a full sheet export.
- The export is not committed. A copy of the v1.4.2 export is at `backend/tests/fixtures/local/full_sheet.xlsx`, which is git-ignored.
- The test runs when that file exists, or when `CLA_FULL_SHEET_XLSX` points elsewhere, and is skipped otherwise.
- Build the committed mini fixture from this file, along with its expected column O values.
- **Temple:** no real response sample is available. Build the fixtures from the shape in section 8. The first live run with the user is an explicit plan step to confirm that shape and the error payloads.
- A small committed fixture, `tests/fixtures/mini_sheet.xlsx`, contains about 6 activities hand-copied with their expected column O values. It always runs.

**Importer tests** (against the mini fixture and mutated copies):
- a missing tab
- a renamed header
- a non-numeric rate
- a dangling item ID
- a truncated table (below 90%)
- an unchanged hash

**Temple client tests:** recorded JSON fixtures for success, player not found, malformed JSON, and timeout, mocked with respx. Includes the cooldown and fallback behaviour.

**API tests:** FastAPI TestClient over a temporary SQLite database.

**Frontend:**
- Vitest for the tag filter logic and time formatting.
- One Playwright smoke test: home → RSN → activities → toggle override → stats, against the backend running on fixtures.

## 14. Left to the builder
- Exact visual styling, layout and component library. Keep it simple and readable, with a dark theme acceptable.
- Time display format. Use `h:mm:ss` like the sheet, switching to days when above 48 h.
- Alembic baseline and migration naming, logging format and project tooling (uv/ruff/pytest, eslint/prettier).
- How the scheduler and the import lock are wired inside the FastAPI lifespan.
- Exact Temple error payload shapes. Discover them on the first live run, keep the parser tolerant, and surface the raw message.
