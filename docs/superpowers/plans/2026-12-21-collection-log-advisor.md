# Collection Log Advisor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A self-hosted web app that reproduces Log Adviser (Main Mukkor's sheet) per RSN. Reference data comes from the live sheet and player logs from TempleOSRS, with the last good copy of each cached.

**Architecture:**
- **Backend:** a FastAPI JSON API backed by SQLite. Its parts:
  - a pure-Python calculation engine (no I/O)
  - a sheet importer that downloads the xlsx export, validates it and stores versioned snapshots
  - a TempleOSRS client with a per-RSN cache and cooldown
- **Frontend:** a React SPA built by Vite. FastAPI serves it from the same container.

**Tech Stack:**
- **Backend:** Python ≥3.12, uv, FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2, Alembic, httpx, openpyxl, APScheduler 3.x, pytest, respx.
- **Frontend:** React 18, TypeScript, Vite, TanStack Table v8, TanStack Query v5, React Router v7 (≥7.18.3; v6 has unfixed advisories), Vitest, Playwright.
- **Packaging:** Docker, docker compose.

**Spec:** `docs/superpowers/specs/2026-12-21-collection-log-advisor-design.md`. Executors read both documents. Section numbers below (§n) refer to the spec.

## Global Constraints

- **Repo layout:**
  - `backend/` contains the Python package `cla` (`backend/cla/`), plus `backend/tests/` and `backend/alembic/`
  - `frontend/`, `docker/`, `docs/`
- **Public repo:** never commit Mukkor's full sheet.
  - `backend/tests/fixtures/local/` is git-ignored and holds `full_sheet.xlsx`, the v1.4.2 export.
  - The only committed sheet data is the generated `backend/tests/fixtures/mini_sheet.xlsx`.
- **Environment variables (defaults):**
  - `SHEET_ID=1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE`
  - `SHEET_REFRESH_CRON="0 4 * * *"`
  - `TEMPLE_CACHE_MINUTES=15`
  - `TEMPLE_COOLDOWN_SECONDS=60`
  - `DATABASE_PATH=/data/app.db`
  - `DATASET_KEEP=5`
  - **Plan additions for testability and offline use:**
    - `SHEET_XLSX_PATH` (unset): read this local file instead of Google
    - `TEMPLE_BASE_URL=https://templeosrs.com`
    - `STATIC_DIR=/app/static`
- **Sheet URL:** `https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx`
- **Temple URL:** `{TEMPLE_BASE_URL}/api/collection-log/player_collection_log.php?player={rsn, spaces→+}&categories=all&onlyitems=1`
  - User-Agent: `collection-log-advisor (self-hosted)`
  - Timeout: 15 s
- **Footer text:** `Data: Log Adviser by Main Mukkor, {version}`, linking to `https://docs.google.com/spreadsheets/d/{SHEET_ID}`.
- **Difficulty bar colours:** <25% `#e40303`, <75% `#f88600`, <100% `#ffed00`, 100% `#00c600`.
- **Time display:** `h:mm:ss`, rounded to the nearest second. Above 48 h, show `Xd Yh`.
  - `null` shows as `—`.
  - A done activity shows as `Done`.
- **No auth:** every RSN is editable by anyone (§2).
- **Commits:** never include model identifiers in commit messages or code.

## Review Focus

1. **First start with no dataset** (Google unreachable, or the first import fails).
   - Every computed endpoint returns 503 with `{"detail": "No dataset loaded yet", "last_attempt": {...}}`.
   - The UI shows the banner rather than a blank table.
   - Test added in Task 7.
2. **Activity names containing `/`, `(` or `'`**, e.g. `Looting skeletons in the ancient cavern (my notes / ancient page)`.
   - Detail and rate routes use `{activity_name:path}`, and the frontend uses `encodeURIComponent`.
   - Test added in Task 7.
3. **RSNs with spaces, mixed case, `_` or `-`**, e.g. `Iron Man`, `iron_man`.
   - These resolve to one profile, `iron man`.
   - The Temple URL uses `player=Iron+Man`.
   - Tests added in Tasks 1 and 6.
4. **Temple returns HTTP 200 with an empty `items` list while a non-empty log is cached.**
   - Treat it as a failure, keep the cache, and set the error `Temple returned an empty log; keeping the cached one`.
   - Test added in Task 6.
5. **A page-open sync and "Sync now" fire together.**
   - The second is refused by the in-flight/cooldown guard, and only one Temple request is made.
   - Test added in Task 6.

---

## File Structure

```
backend/
  pyproject.toml                 deps, pytest config (testpaths=tests)
  alembic.ini, alembic/          migrations (env.py reads cla.config)
  cla/
    config.py                    Settings (pydantic-settings)
    rsn.py                       normalize_rsn
    engine/model.py              frozen dataclasses: Dataset, Activity, MapRow, Slot, PlayerState, RateOverride, results
    engine/calc.py               compute_activities, activity_detail
    engine/summary.py            compute_stats, slot_rows
    importer/headers.py          tab/header alias table
    importer/parse.py            parse_workbook, SheetFormatError
    importer/validate.py         validate_dataset, dataset_counts, content_hash
    importer/service.py          ImportService (fetch, lock, persist)
    temple/client.py             temple_url, fetch_temple_log, TempleLog, TempleError
    temple/service.py            SyncService, sync_status
    db/models.py                 SQLAlchemy tables (§10)
    db/session.py                engine/sessionmaker, run_migrations
    db/datasets.py               save/load/activate/prune dataset, attempts
    db/profiles.py               profiles, logs, overrides
    api/app.py                   create_app, lifespan, scheduler, static
    api/deps.py                  DatasetCache, dependencies
    api/schemas.py               Pydantic response/request models
    api/routes_dataset.py        /api/dataset*, /api/activities
    api/routes_rsn.py            /api/rsns, /api/rsn/*
  tests/
    fixtures/build_mini_sheet.py, mini_sheet.xlsx, temple_ok.json, temple_not_found.json
    fixtures/local/full_sheet.xlsx   (git-ignored)
    test_*.py
frontend/
  package.json, vite.config.ts, tsconfig.json, index.html, playwright.config.ts
  src/main.tsx, src/App.tsx
  src/api/types.ts, src/api/client.ts
  src/lib/format.ts, src/lib/tagFilter.ts (+ .test.ts)
  src/components/Layout.tsx, SyncBar.tsx, ActivityDrawer.tsx, DifficultyBars.tsx
  src/pages/Home.tsx, Activities.tsx, Slots.tsx, Stats.tsx, Settings.tsx
  e2e/smoke.spec.ts, e2e/temple_stub.py
docker/Dockerfile, docker-compose.yml, README.md
```

---

### Task 1: Backend scaffold, domain model, RSN normalisation

**Files:**
- Create: `backend/pyproject.toml`, `backend/cla/__init__.py`, `backend/cla/config.py`, `backend/cla/rsn.py`, `backend/cla/engine/__init__.py`, `backend/cla/engine/model.py`
- Test: `backend/tests/test_rsn.py`, `backend/tests/test_config.py`

**Interfaces:**
- Produces:
  - `normalize_rsn(raw: str) -> str`
  - `Settings` with fields `sheet_id`, `sheet_refresh_cron`, `temple_cache_minutes`, `temple_cooldown_seconds`, `database_path`, `dataset_keep`, `sheet_xlsx_path: str | None`, `temple_base_url`, `static_dir`. Env names are as in Global Constraints, with no prefix.
  - `get_settings() -> Settings` (lru-cached)
- `engine/model.py`: frozen dataclasses (`@dataclass(frozen=True, slots=True)`):
  - `Activity(idx: int, name: str, cph_main: float | None, cph_iron: float | None, extra_hours: float, tags: tuple[str, ...], notes: str, source: str)`
  - `MapRow(activity_idx: int, seq: int, item_id: int, requires_previous: bool, exact: bool, independent: bool, drop_rate: float)`. It has a property `category -> Literal["neither","independent","exact","exact_independent"]`.
  - `Slot(item_id: int, name: str, difficulty: int)`
  - `Dataset(version: str, date: str | None, activities: tuple[Activity, ...], rows: tuple[MapRow, ...], slots: Mapping[int, Slot])`
    - `activity_by_name(name) -> Activity | None`
    - `rows_for(idx) -> tuple[MapRow, ...]`, which returns rows sorted by `seq` and is precomputed in `__post_init__` via `object.__setattr__`
  - `RateOverride(cph: float | None, extra_hours: float | None)`
  - `PlayerState(completed: frozenset[int], ironman: bool, rate_overrides: Mapping[str, RateOverride])`
  - `ActivityResult`, with fields exactly: `idx, name, cph, extra_hours, cph_is_custom, extra_is_custom, started, done, time_next_hours, time_next_sheet_hours, fastest_item_id, fastest_slot, easiest_item_id, easiest_slot, difficulty, slots_left, slots_total, pct_complete, tags`. Optional values are `None`.
  - `ItemDetail(item_id, name, category, k, difficulty, state: Literal["completed","active","locked"], requires_previous)`
  - `ActivityDetail(result: ActivityResult, items: tuple[ItemDetail, ...], default_cph: float | None, default_extra_hours: float, notes: str, source: str)`
  - `DifficultyStat(difficulty, count, completed, cum_count, cum_completed)`
  - `Stats(completed: int, total: int, by_difficulty: tuple[DifficultyStat, ...])`
  - `SlotRow(item_id, name, difficulty, completed: bool, source: Literal["temple","override"] | None, overridden: bool, activity_count: int)`

- [ ] **Step 1: Create the uv project.**
  - In `backend/`, run `uv init --package --name cla --python ">=3.12"`, then move the package to `backend/cla`, a flat layout.
  - Add the runtime deps: `fastapi uvicorn[standard] pydantic-settings sqlalchemy alembic httpx openpyxl apscheduler<4`.
  - Add the dev deps: `pytest respx`.
  - Set `[tool.pytest.ini_options] testpaths=["tests"]`.
- [ ] **Step 2: Write failing tests.**

```python
# tests/test_rsn.py
@pytest.mark.parametrize("raw", ["Iron Man", "iron_man", " IRON-man ", "iron   man"])
def test_normalize_variants(raw): assert normalize_rsn(raw) == "iron man"

# tests/test_config.py
def test_defaults(monkeypatch):
    s = Settings()
    assert s.sheet_refresh_cron == "0 4 * * *" and s.temple_cache_minutes == 15
    assert s.temple_cooldown_seconds == 60 and s.dataset_keep == 5
    assert s.temple_base_url == "https://templeosrs.com" and s.sheet_xlsx_path is None
```

- [ ] **Step 3: Run `cd backend && uv run pytest`.** Expected: FAIL (import errors).
- [ ] **Step 4: Implement `config.py`, `rsn.py` and `engine/model.py` as specified in Interfaces.** `normalize_rsn` lowercases, maps `_` and `-` to spaces, collapses whitespace and strips.
- [ ] **Step 5: Run `uv run pytest`.** Expected: PASS.
- [ ] **Step 6: Commit** `backend/` with the message "Backend scaffold, domain model, RSN normalisation".

---

### Task 2: Calculation engine (activities, both methods)

**Files:**
- Create: `backend/cla/engine/calc.py`
- Test: `backend/tests/test_calc.py`

**Interfaces:**
- Consumes: the Task 1 model.
- Produces:
  - `compute_activities(ds: Dataset, player: PlayerState) -> list[ActivityResult]`, in dataset order.
  - `activity_detail(ds: Dataset, player: PlayerState, name: str) -> ActivityDetail | None`

**Rules** (copy from spec §7; summarised so the tests below are unambiguous):
- **Inputs:**
  - `cph` = override, else iron or main. If iron is `None`, fall back to main.
  - `extra` = override, else the sheet value.
  - `started` = any row's item is in `completed`.
- **Active:** `not completed and (not requires_previous or previous row of same activity completed)`. A first row with `requires_previous` is treated as not requiring it.
- **Improved method:**
  - `extra_eff = 0 if started else extra`
  - `P = 1 − (1 − min(1, Σ_neither 1/K)) × Π_indep(1 − 1/K)`
  - `t_rand = (1/P)/cph + extra_eff`
  - `t_exact = min K(exact ∪ E&I)/cph + extra_eff`
  - `time_next = min` of the available terms
  - **Fastest:** from the winning term, the smallest K, with the smallest item ID on ties. On an exact tie between `t_rand` and `t_exact`, prefer exact.
- **Sheet method:**
  - `E_neither = 1/Σ(1/K)`
  - for each of the other categories, `E` = the smallest K
  - each `time = E/cph + extra` (always the full `extra`)
  - `time_next_sheet` = the minimum
- **Edge cases:**
  - If `cph` is `None` or 0, both times are `None`.
  - `done` = no uncompleted items. When done, both times are `None`, as are fastest and easiest.
- **Difficulty:** the minimum difficulty over active rows. Easiest slot = the smallest item ID among active rows with that difficulty.
- **Slots:**
  - `slots_total` = distinct item IDs; `slots_left` = distinct uncompleted IDs
  - `pct_complete = 1 − left/total`
- **Detail item state:** `completed`, `active`, or `locked` (uncompleted and not active).

- [ ] **Step 1: Write failing tests.** Use hand-built datasets in a helper `make_ds(activities, rows, slots)`. Slot names are `f"Item {id}"`, and difficulties are as listed.

```python
# Activity 1 "Mixed": cph_main=10, cph_iron=5, extra=1
#   101 neither K=100 d3 | 102 neither K=200 d2 | 103 independent K=50 d4 | 104 exact K=500 d1
def test_mixed_nothing_completed():
    r = only(compute_activities(ds, player()))
    assert r.time_next_hours == approx(3.8818443804)      # 1/0.0347/10 + 1
    assert r.time_next_sheet_hours == approx(6.0)         # 50/10 + 1
    assert r.fastest_item_id == 103 and r.easiest_item_id == 104 and r.difficulty == 1
    assert (r.slots_left, r.slots_total, r.started, r.done) == (4, 4, False, False)

def test_mixed_started_drops_extra_improved_only():
    r = only(compute_activities(ds, player(completed={101})))
    assert r.time_next_hours == approx(4.016064257)       # 1/0.0249/10 + 0
    assert r.time_next_sheet_hours == approx(6.0)         # sheet keeps extra
    assert r.started and r.pct_complete == approx(0.25)

def test_ironman_uses_iron_rate():
    assert only(compute_activities(ds, player(ironman=True))).time_next_sheet_hours == approx(11.0)

def test_rate_override():
    r = only(compute_activities(ds, player(rates={"Mixed": RateOverride(cph=20, extra_hours=None)})))
    assert r.cph == 20 and r.cph_is_custom and not r.extra_is_custom
    assert r.time_next_sheet_hours == approx(3.5)

# Activity 2 "Chain": cph=4, extra=2; 201 exact K=1 rp=F d2 | 202 exact K=9 rp=T d3 | 203 exact K=40 rp=T d1
def test_chain_locks_and_easiest_uses_active_rows():
    r = only(compute_activities(chain_ds, player()))
    assert r.time_next_hours == approx(2.25) and r.fastest_item_id == 201
    assert r.difficulty == 2 and r.easiest_item_id == 201   # 203 (d1) is locked
def test_chain_after_first_tier():
    r = only(compute_activities(chain_ds, player(completed={201})))
    assert r.time_next_hours == approx(2.25) and r.time_next_sheet_hours == approx(4.25)
    assert r.fastest_item_id == 202
def test_chain_all_done():
    r = only(compute_activities(chain_ds, player(completed={201, 202, 203})))
    assert r.done and r.time_next_hours is None and r.easiest_item_id is None and r.pct_complete == 1.0

# Activity 3 "Dup": cph=100, extra=0; item 301 neither K=81000 AND item 301 E&I K=75000
def test_duplicate_item_counts_once_and_exact_wins():
    r = only(compute_activities(dup_ds, player()))
    assert r.slots_total == 1 and r.time_next_hours == approx(750.0) and r.time_next_sheet_hours == approx(750.0)

def test_no_rate(): # Mixed with cph_main=0
    r = only(compute_activities(no_rate_ds, player()))
    assert r.time_next_hours is None and r.time_next_sheet_hours is None and not r.done

def test_detail_states():
    d = activity_detail(chain_ds, player(completed={201}), "Chain")
    assert [i.state for i in d.items] == ["completed", "active", "locked"]
    assert activity_detail(chain_ds, player(), "Nope") is None
```

- [ ] **Step 2: Run `uv run pytest tests/test_calc.py`.** Expected: FAIL.
- [ ] **Step 3: Implement `calc.py`.** One private `_evaluate(activity, rows, ds, player)` should feed both public functions.
- [ ] **Step 4: Run `uv run pytest tests/test_calc.py`.** Expected: PASS.
- [ ] **Step 5: Commit** with the message "Calculation engine: improved and sheet methods".

---

### Task 3: Stats and slot rows

**Files:**
- Create: `backend/cla/engine/summary.py`
- Test: `backend/tests/test_summary.py`

**Interfaces:**
- Produces:
  - `compute_stats(ds: Dataset, completed: frozenset[int]) -> Stats`. It covers all slots, with difficulties 1–10 always present, including zero-count ones.
  - `slot_rows(ds: Dataset, temple_items: frozenset[int], overrides: frozenset[int]) -> list[SlotRow]`, ordered as in `ds.slots`.
    - `completed = id in temple or id in overrides`
    - `source = "temple"` if the item is in temple, else `"override"` if overridden, else `None`
    - `activity_count` = the number of map rows with that item ID, the same as the sheet's COUNTIF

- [ ] **Step 1: Write failing tests.** Use slots with difficulties [1, 1, 2, 5], completed {first slot}.
  - `by_difficulty[0] == DifficultyStat(1, 2, 1, 2, 1)`
  - `by_difficulty[1].cum_count == 3`
  - `by_difficulty[4] == DifficultyStat(5, 1, 0, 4, 1)`
  - `len(by_difficulty) == 10`
  - `stats.completed == 1` and `stats.total == 4`
  - Slot rows: for an item both in Temple and overridden, `source == "temple"` and `overridden is True`. An item in neither has `source is None`. `activity_count` is 2 for an item mapped by two rows.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement `summary.py`.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** with the message "Stats and slot rows".

---

### Task 4: Sheet importer (parse, validate, hash) with fixtures and parity

**Files:**
- Create:
  - `backend/cla/importer/{__init__,headers,parse,validate}.py`
  - `backend/tests/fixtures/build_mini_sheet.py`
  - `backend/tests/fixtures/mini_sheet.xlsx` (generated and committed)
  - `backend/tests/conftest.py`
- Test: `backend/tests/test_importer.py`, `backend/tests/test_parity.py`

**Interfaces:**
- Consumes: the Task 1 model and Task 2 `compute_activities`.
- Produces:
  - `parse_workbook(data: bytes) -> Dataset`. It raises `SheetFormatError(reasons: list[str])`, and each reason names the tab, and the header or row.
  - `DatasetCounts(activities: int, rows: int, slots: int)`
  - `dataset_counts(ds) -> DatasetCounts`
  - `validate_dataset(ds: Dataset, previous: DatasetCounts | None) -> list[str]` (empty means valid)
  - `content_hash(ds) -> str`, a sha256 hex of canonical JSON
- conftest fixtures:
  - `mini_bytes` (bytes of `mini_sheet.xlsx`)
  - `mini_ds` (parsed)
  - `full_sheet_path`, which is a `Path`, and skips the test if neither `CLA_FULL_SHEET_XLSX` nor `tests/fixtures/local/full_sheet.xlsx` exists

**Facts observed in the v1.4.2 export (openpyxl, `data_only=True`):**
- **Tabs:** `Activity details`, `Activity map` and `List of log slots` each have headers on row 1.
- **`List of log slots`:**
  - row 2 is a sub-header whose Item ID is `None`, so skip it
  - headers: `Item ID`, `Slot name`, `Slot Difficulty`
- **`Activity details` headers:** `Index`, `Activity name`, `Completions/hr (main)`, `Completions/hr (iron)`, `Extra time to first completion (hours)`, `Tags`, `Notes`, `Verification source`
- **`Activity map` headers:** `Activity index`, `Item ID`, `Requires previous`, `Exact`, `Independent`, `Drop rate (attempts)`
- **Version:** `Change log and credits!A2 == "v 1.4.2"`. B2 is a `datetime`; store it as an ISO date string.
- **Types:**
  - IDs, indexes and difficulties arrive as floats; require them to be integral.
  - Flags arrive as `bool`.
- **`List of activities` column 15 (`Time to next log slot`)** arrives as a `timedelta`, or the string `"Done!"`.

- [ ] **Step 1: Write `build_mini_sheet.py FULL OUT`.**
  - It copies the header row plus the rows for activity indexes `{1, 3, 4, 93, 121, 131, 139}`:
    - from `Activity details` and `Activity map`, the rows with those indexes
    - from `List of log slots`, the slots those map rows reference, plus the row-2 sub-header
    - `Change log and credits` A2:B2
    - the same activities' rows from `List of activities`, with columns Index, Activity name and Time to next log slot
  - Run it to produce `mini_sheet.xlsx`. Expected: a file under 50 KB.
- [ ] **Step 2: Write failing tests.**

```python
def test_parse_mini(mini_ds):
    assert mini_ds.version == "v 1.4.2" and len(mini_ds.activities) == 7
    sire = mini_ds.activity_by_name("Killing abyssal sire (on task)")
    assert sire.idx == 1 and sire.cph_main == 50 and sire.cph_iron == 44
    assert [r.item_id for r in mini_ds.rows_for(1)][:3] == [13262, 25624, 7979]
    assert mini_ds.slots[25624].name == "Unsired"

@pytest.mark.parametrize("mutation, reason_fragment", [
    (drop_tab("Activity map"), "Activity map"),
    (rename_header("Activity details", "Completions/hr (main)", "CPH"), "Completions/hr (main)"),
    (set_cell("Activity details", 2, "Completions/hr (main)", "fast"), "Activity details row 2"),
    (set_cell("Activity map", 2, "Item ID", 999999), "999999"),
])
def test_rejects(mini_bytes, mutation, reason_fragment):
    with pytest.raises(SheetFormatError) as e: parse_workbook(mutation(mini_bytes))
    assert any(reason_fragment in r for r in e.value.reasons)

def test_validate_truncation(mini_ds):
    prev = DatasetCounts(activities=100, rows=1000, slots=1000)
    assert any("90%" in r for r in validate_dataset(mini_ds, prev))
    assert validate_dataset(mini_ds, None) == []

def test_hash_stable(mini_bytes):
    assert content_hash(parse_workbook(mini_bytes)) == content_hash(parse_workbook(mini_bytes))

def test_mini_parity(mini_bytes, mini_ds):      # always runs
    assert_parity(mini_bytes, mini_ds)
# test_parity.py
def test_full_parity(full_sheet_path):          # skipped if file absent
    data = full_sheet_path.read_bytes(); assert_parity(data, parse_workbook(data))
```

  `assert_parity` reads the `List of activities` tab and compares each activity's `time_next_sheet_hours` from `compute_activities(ds, PlayerState(frozenset(), False, {}))` with the sheet value, which is a `timedelta` or `"Done!"`:
  - for a `timedelta`, require them to match within `abs=1/3600`
  - for `"Done!"`, require `done`

  Mutation helpers live in `conftest.py` and edit the workbook with openpyxl (not read-only), then save it to bytes.
- [ ] **Step 3: Run `uv run pytest tests/test_importer.py tests/test_parity.py`.** Expected: FAIL.
- [ ] **Step 4: Implement the importer.**
  - `headers.py` holds `HEADERS = {tab: {field: [accepted header texts...]}}`, matched case-insensitively and with whitespace trimmed. This is the one place to add aliases when Mukkor renames something.
  - Parsing:
    - stop at the first row whose key column is empty, except the slots sub-header
    - keep the source row number as `seq`
    - convert blank extra hours to 0 and blank cph to `None`
    - split tags on `,` and strip them
  - Validation runs the §6.3 checks.
    - Type errors are collected while parsing, so the reasons are reported together.
    - Referential checks are in `parse`.
    - The 90% size check is in `validate_dataset`.
- [ ] **Step 5: Run `uv run pytest`.** Expected: PASS, including `test_full_parity` with all 263 activities matching.
- [ ] **Step 6: Commit.** Include the importer, the tests, `build_mini_sheet.py` and `mini_sheet.xlsx`. Do **not** commit `fixtures/local/`. Message: "Sheet importer with validation and parity tests".

---

### Task 5: Database, dataset persistence and import service

**Files:**
- Create:
  - `backend/cla/db/{__init__,models,session,datasets}.py`
  - `backend/alembic.ini`, `backend/alembic/env.py`
  - `backend/alembic/versions/0001_initial.py`
  - `backend/cla/importer/service.py`
- Test: `backend/tests/test_datasets.py`, `backend/tests/test_import_service.py`

**Interfaces:**
- Consumes: Task 4 `parse_workbook`, `validate_dataset`, `dataset_counts`, `content_hash`, `SheetFormatError`.
- Produces:
  - `make_session_factory(database_path: str) -> sessionmaker`. It enables SQLite WAL and foreign keys.
  - `run_migrations(database_path: str) -> None`, which runs Alembic `upgrade head` programmatically.
  - `db/datasets.py`:
    - `save_dataset(s, ds, content_hash) -> int`
    - `active_dataset(s) -> tuple[int, str] | None`, which returns `(id, hash)`
    - `activate(s, dataset_id)`
    - `load_dataset(s, dataset_id) -> Dataset`
    - `prune_datasets(s, keep: int)`
    - `start_attempt(s) -> int`
    - `finish_attempt(s, attempt_id, ok: bool, error: str | None, dataset_id: int | None)`
    - `latest_attempt(s) -> ImportAttemptRow | None`
  - `ImportService(session_factory, settings, fetch: Callable[[], bytes] | None = None, on_change: Callable[[], None] = lambda: None)`
    - `.refresh() -> int`, which returns the attempt ID and blocks
    - `.refresh_async() -> int`. It starts a thread; if one is already running, it returns the running attempt's ID.
    - `.running: bool`
    - The default `fetch` reads `settings.sheet_xlsx_path` if set, else GETs the Google export URL with httpx (timeout 60 s).
- Tables are exactly as in §10. `tags` and `items` are JSON columns.

- [ ] **Step 1: Write failing tests.**
  - `save_dataset` then `load_dataset` round-trips `mini_ds`; compare with `==` on the dataclasses.
  - With `keep=2` after saving 3 datasets, 2 remain and the active one is kept.
  - `refresh()` on an empty database creates the active dataset and `attempt.ok == True`.
  - A second `refresh()` with the same bytes: the attempt is ok, `dataset_id` is the same as before, and the dataset count is unchanged (hash match).
  - `refresh()` with bytes from `rename_header(...)`: `ok == False`, the error contains `Completions/hr (main)`, and the active dataset is unchanged.
  - `refresh()` when `fetch` raises `httpx.ConnectError`: `ok == False`, and the error starts with `Download failed:`.
  - `on_change` is called once, only when a new dataset is activated.
  - Calling `refresh_async()` twice while the first is blocked returns the same attempt ID. Test this with a fetch that waits on a `threading.Event`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.**
  - Generate `0001_initial` with autogenerate from `models.py`.
  - Make `env.py` take the URL from `config.attributes["database_path"]`, falling back to `get_settings()`.
  - The import service flow: start attempt → fetch → parse → validate against the active dataset's counts → hash compare → save + activate + prune → finish attempt.
  - Wrap any exception as a failed attempt whose error text is the joined reasons.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** with the message "Database, dataset snapshots, import service".

---

### Task 6: TempleOSRS client and sync service

**Files:**
- Create: `backend/cla/temple/{__init__,client,service}.py`, `backend/cla/db/profiles.py`
- Create fixtures: `backend/tests/fixtures/temple_ok.json`, `temple_not_found.json`
- Test: `backend/tests/test_temple.py`

**Interfaces:**
- Produces:
  - `temple_url(base: str, rsn_display: str) -> str`
  - `TempleLog(total: int, items: dict[int, int])`
  - `class TempleError(Exception)`. Its message is the user-facing reason.
  - `fetch_temple_log(client: httpx.Client, base: str, rsn_display: str) -> TempleLog`
    - success = status 200, JSON, and a list at `data.items`
    - any top-level or `data`-level `error` key raises `TempleError` with that text
    - other failures raise `TempleError` with `"Temple request failed: ..."` or `"Unexpected Temple response"`
  - `db/profiles.py`:
    - `get_or_create_profile(s, rsn_display) -> Profile`. It updates `display_name` and `last_viewed_at`.
    - `get_log(s, key) -> PlayerLog | None`
    - `upsert_log(s, key, TempleLog, at)`
    - `set_sync_error(s, key, msg | None)`
    - `list_profiles(s, limit=20)`
    - `item_overrides(s, key) -> frozenset[int]`
    - `set_item_override(s, key, item_id, on: bool)`
    - `rate_overrides(s, key) -> dict[str, RateOverride]`
    - `set_rate_override(s, key, name, RateOverride | None)`
    - `set_ironman(s, key, bool)`
  - `SyncStatus(state: Literal["fresh","fallback","never"], synced_at: datetime | None, error: str | None, syncing: bool)`
  - `SyncService(session_factory, settings, client_factory=httpx.Client, clock=utcnow)`
    - `.needs_sync(key) -> bool`: true if there is no log, or the log is older than the cache window
    - `.begin(key) -> bool`: false if this key is in flight or its last attempt is within the cooldown; otherwise it stamps `last_sync_attempt_at` and marks the key in flight
    - `.run(key) -> None`: fetch, then store or record the error, and finally clear in-flight
    - `.status(key) -> SyncStatus`
    - The in-flight set is guarded by a `threading.Lock`.
  - `sync_status` states:
    - `never`: no log
    - `fallback`: a log, and `last_sync_error` set
    - `fresh`: otherwise
- `temple_ok.json` (assumed shape, §8): `{"data": {"player": "Test Player", "total_collections_finished": 2, "items": [{"id": 25624, "count": 1}, {"id": 29895, "count": 3}]}}`
- `temple_not_found.json`: `{"error": {"Code": 402, "Message": "Player not found"}}`. The message must surface; stringify nested dicts sensibly.

- [ ] **Step 1: Write failing tests** (respx mocks; the clock is injected).
  - `temple_url("https://templeosrs.com", "Iron Man")` ends with `player=Iron+Man&categories=all&onlyitems=1`. The request sends the User-Agent from Global Constraints.
  - Parsing the ok fixture gives `TempleLog(total=2, items={25624: 1, 29895: 3})`.
  - The not-found fixture raises `TempleError` whose message contains `Player not found`. HTTP 500, invalid JSON and `httpx.TimeoutException` each raise `TempleError`.
  - `run` success stores the log, and `status` is `fresh`. A later `run` that fails keeps the old log, and `status` is `fallback` with the error text.
  - **Review Focus #4:** with a cached log of 2 items, a response with `items: []` makes `status` `fallback` with error `Temple returned an empty log; keeping the cached one`. The cached log is unchanged.
  - **Review Focus #5:** after `begin(key)` returns `True`, a second `begin(key)` returns `False`. After `run`, `begin` within 60 s returns `False`, and at 61 s it returns `True`. The respx route was called exactly once.
  - `needs_sync`: true with no log, false at 14 min, true at 16 min.
  - **Review Focus #3:** `get_or_create_profile(s, "Iron_Man")` and `(s, "iron man")` return the same row, and `display_name` is the last one entered.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement the client, service and `db/profiles.py`.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** with the message "TempleOSRS client, log cache and sync service".

---

### Task 7: HTTP API, app wiring and scheduler

**Files:**
- Create: `backend/cla/api/{__init__,app,deps,schemas,routes_dataset,routes_rsn}.py`
- Test: `backend/tests/test_api.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `create_app(settings: Settings, *, start_scheduler: bool = True, import_service=None, sync_service=None) -> FastAPI`
  - `create_default_app() -> FastAPI`, which returns `create_app(get_settings())` and is used by uvicorn `--factory cla.api.app:create_default_app`
- **Lifespan:**
  1. `run_migrations`
  2. build the services
  3. if there is no active dataset, `import_service.refresh_async()`
  4. if `start_scheduler`, start an APScheduler `BackgroundScheduler` with `CronTrigger.from_crontab(settings.sheet_refresh_cron)` → `refresh_async`
  5. shut down on exit
- `DatasetCache`:
  - `.get() -> Dataset | None` loads the active dataset once.
  - `.invalidate()` is the import service's `on_change`.
- **Static files:** if `settings.static_dir` exists, mount it at `/`. Unknown non-`/api` paths fall back to `index.html`, for SPA routing.
- **Routes:** exactly the table in spec §11, with these specifics.
  - `GET /api/dataset` → `{version, date, fetched_at, active: bool, last_attempt: {started_at, finished_at, ok, error} | null, refreshing: bool}`
  - `POST /api/dataset/refresh` → `{attempt_id}` (202)
  - `GET /api/activities?ironman=false` (browse mode)
  - `GET /api/rsn/{rsn}` → `{rsn_key, display_name, is_ironman, sync: SyncStatus}`
    - creates or updates the profile
    - if `needs_sync` and `begin` succeed, schedules `run` via `BackgroundTasks` and reports `syncing: true`
  - `POST /api/rsn/{rsn}/sync` → 202 with the status, or 429 with `{"detail": "Sync cooling down", "sync": ...}` when `begin` is false
  - `GET /api/rsn/{rsn}/activities/{activity_name:path}` and `PUT|DELETE /api/rsn/{rsn}/rates/{activity_name:path}` (Review Focus #2)
    - PUT body: `{cph: float|null >= 0, extra_hours: float|null >= 0}`
    - both null means delete
    - an unknown activity name returns 404 unless it is an existing orphan being deleted
  - `PUT|DELETE /api/rsn/{rsn}/overrides/{item_id}` → 404 if the item is not in the active dataset (PUT only)
  - `GET /api/rsn/{rsn}/slots`, `/stats` and `/orphans` → `{rates: [{activity_name, cph, extra_hours}], items: [{item_id}]}`
  - `PUT /api/rsn/{rsn}/settings` with `{is_ironman: bool}`
  - The player's completed set = Temple log items ∪ item overrides.
  - Any computed route with no dataset → 503 `{"detail": "No dataset loaded yet", "last_attempt": ...}` (Review Focus #1).
- Response models in `schemas.py` mirror the engine dataclasses field-for-field, plus `SyncStatus`.

- [ ] **Step 1: Write failing tests.**
  - **Setup:** `TestClient(create_app(settings(tmp_path, sheet_xlsx_path=mini), start_scheduler=False))`, with Temple mocked by respx from `temple_ok.json`. Wait for the startup import: poll `GET /api/dataset` until `active`, with a 5 s cap.
  - **Browse:** `GET /api/activities` returns 7 rows. Sire's `time_next_sheet_hours ≈ 1.970258` (within 1/3600).
  - **RSN:** `GET /api/rsn/Test%20Player` → `rsn_key == "test player"`. After the background sync, `/slots` marks 25624 `completed` with `source == "temple"`.
  - **Overrides:**
    - `PUT /overrides/13262` → `/slots` shows `source == "override"`
    - `PUT /overrides/999999` → 404
    - `DELETE /overrides/13262` clears it
  - **Review Focus #2:** `PUT /rates/Looting%20skeletons%20in%20the%20ancient%20cavern%20(my%20notes%20%2F%20ancient%20page)` with `{"cph": 10}` → 200. `GET /activities/<same>` returns `cph == 10` and `cph_is_custom`.
  - **Orphans:** insert a rate override for `"Old activity"` directly through `db/profiles.py` → `/orphans` lists it. `DELETE /rates/Old%20activity` → 204.
  - **Settings:** `PUT /settings {"is_ironman": true}` → Sire's `cph == 44`.
  - **Sync cooldown:** a second `POST /sync` straight away → 429.
  - **Review Focus #1:** an app whose `sheet_xlsx_path` points to a missing file → `GET /api/activities` returns 503 with `last_attempt.ok == False`.
- [ ] **Step 2: Run `uv run pytest tests/test_api.py`.** Expected: FAIL.
- [ ] **Step 3: Implement the app, dependencies, schemas and routes.**
- [ ] **Step 4: Run `uv run pytest`.** Expected: all backend tests PASS.
- [ ] **Step 5: Commit** with the message "HTTP API, app wiring, scheduler".

---

### Task 8: Frontend scaffold, API client, utilities, layout and home

**Files:**
- Create:
  - `frontend/` (Vite React-TS template)
  - `src/api/types.ts`, `src/api/client.ts`
  - `src/lib/format.ts`, `src/lib/tagFilter.ts` (+ `.test.ts`)
  - `src/components/Layout.tsx`, `src/pages/Home.tsx`, `src/App.tsx`
- Test: `src/lib/format.test.ts`, `src/lib/tagFilter.test.ts`

**Interfaces:**
- Consumes: the Task 7 JSON shapes. `types.ts` mirrors `schemas.py` and keeps the snake_case field names as returned, so no mapping layer is needed.
- Produces:
  - `formatHours(h: number | null, done?: boolean): string`
  - `type TagState = Map<string, "include" | "exclude">`
  - `cycleTag(state, tag): TagState`, which cycles off → include → exclude → off
  - `matchesTags(tags: string[], state: TagState): boolean`
  - API functions in `client.ts`, one per route in Task 7. All RSN and activity-name path segments go through `encodeURIComponent`.
  - `ApiError(status, body)`

- [ ] **Step 1: Scaffold.**
  - Run `npm create vite@latest frontend -- --template react-ts`.
  - Add `@tanstack/react-table @tanstack/react-query react-router@^7.18.3`, and the dev deps `vitest @playwright/test`.
  - Set the Vite dev proxy to `/api → http://127.0.0.1:8000`.
  - Set `build.outDir = "dist"`.
- [ ] **Step 2: Write failing Vitest tests.**

```ts
expect(formatHours(1.970258196)).toBe("1:58:13");
expect(formatHours(0.5)).toBe("0:30:00");
expect(formatHours(50)).toBe("2d 2h");
expect(formatHours(null)).toBe("—");
expect(formatHours(null, true)).toBe("Done");
const s = cycleTag(cycleTag(new Map(), "pvp"), "pvp");            // exclude
expect(matchesTags(["boss", "pvp"], s)).toBe(false);
expect(matchesTags(["boss"], cycleTag(new Map(), "boss"))).toBe(true);
expect(matchesTags(["skilling"], cycleTag(new Map(), "boss"))).toBe(false);
expect(cycleTag(s, "pvp").has("pvp")).toBe(false);
```

- [ ] **Step 3: Run `npx vitest run`.** Expected: FAIL.
- [ ] **Step 4: Implement the utilities, client, layout and home page.**
  - `Layout`:
    - a header with the RSN switcher (text input → navigate to `/rsn/:rsn`)
    - nav links: Activities, Slots, Stats, Settings
    - a dataset banner shown when `last_attempt.ok === false` (with the error text and time) or when `fetched_at` is more than 7 days old
    - the footer from Global Constraints
  - `Home`: RSN input, recent RSNs (`GET /api/rsns`), a "Browse without an RSN" link to `/browse`, and the dataset version.
  - Routes:
    - `/`
    - `/browse`, the Activities page in browse mode
    - `/rsn/:rsn` (Activities)
    - `/rsn/:rsn/slots`, `/rsn/:rsn/stats`, `/rsn/:rsn/settings`
- [ ] **Step 5: Run `npx vitest run && npm run build`.** Expected: PASS, and the build succeeds.
- [ ] **Step 6: Commit** with the message "Frontend scaffold, API client, layout, home".

---

### Task 9: Activities page, sync bar and activity drawer

**Files:**
- Create: `src/pages/Activities.tsx`, `src/components/SyncBar.tsx`, `src/components/ActivityDrawer.tsx`

**Interfaces:**
- Consumes: the Task 8 client, `formatHours`, `cycleTag` and `matchesTags`.

**Behaviour** (spec §12):
- **SyncBar:**
  - state text:
    - fresh: `Synced {relative} ago`
    - fallback: `Showing log from {relative} ago — Temple unavailable: {error}`, in warning style
    - never: `No log available — {error}`
  - the never state also links to `https://templeosrs.com/faq.php#FAQ_23`
  - a **Sync now** button; on a 429 it shows "Cooling down"
  - an Ironman toggle that calls `PUT /settings`; in browse mode it sets the `?ironman=` query parameter instead
  - while `sync.syncing`, refetch the RSN every 2 s until it is false, then invalidate the activities query
- **Table columns:** Activity, Time to next slot, Sheet method (muted; a column toggle, on by default), Fastest slot, Easiest slot, Difficulty, Slots (`left/total`), % complete, Tags.
- **Sorting:** default is time ascending. `done` and null-time rows always sort last, whatever the direction.
- **Filters:** tag chips built from all tags in the data (click cycles), name search, difficulty min/max, and "Hide done".
- **Drawer** (row click):
  - the item list with state badges (completed / active / locked), category and K
  - both times
  - number inputs for completions/hr and extra hours, pre-filled with the effective values
  - a "custom" marker and Reset (`DELETE /rates/...`)
  - Save calls `PUT /rates/...`
  - hidden in browse mode

- [ ] **Step 1: Implement the three components with TanStack Table and TanStack Query.**
- [ ] **Step 2: Manual check.**
  - Run the backend with `SHEET_XLSX_PATH=backend/tests/fixtures/local/full_sheet.xlsx uv run uvicorn --factory cla.api.app:create_default_app` and `npm run dev`.
  - In a browser (headless Playwright screenshot, `deviceScaleFactor: 1`), go to `/browse`.
  - Expected: 263 rows. Sorted by time, the first row's time is under a minute. Sire shows `1:58:13` in the Sheet method column.
- [ ] **Step 3: Run `npx vitest run && npm run build`.** Expected: PASS.
- [ ] **Step 4: Commit** with the message "Activities page, sync bar, activity drawer".

---

### Task 10: Slots, Stats and Settings pages

**Files:**
- Create: `src/pages/Slots.tsx`, `src/pages/Stats.tsx`, `src/pages/Settings.tsx`, `src/components/DifficultyBars.tsx`

**Behaviour:**
- **Slots:**
  - columns: Slot, Difficulty, Completed, Source, Override (checkbox → PUT/DELETE `/overrides/{id}` with an optimistic update), Activity count
  - filters: search, difficulty, and completed (all / yes / no)
- **Stats:**
  - overall `completed / total (pct%)`
  - `DifficultyBars` for individual (count, completed) and cumulative (`1`, `1 - 2`, … `1 - 10` labels, as in the sheet), coloured by the Global Constraints thresholds
- **Settings:**
  - lists of custom rates (with reset) and item overrides (with remove)
  - an Orphans section from `/orphans`; each orphaned rate has a "Re-assign to…" select of current activity names (PUT new, DELETE old) and a Delete button

- [ ] **Step 1: Write a Vitest test for the colour helper** `barColour(pct)`, exported from `DifficultyBars.tsx`:
  - `barColour(0.2) === "#e40303"`
  - `barColour(0.5) === "#f88600"`
  - `barColour(0.99) === "#ffed00"`
  - `barColour(1) === "#00c600"`
- [ ] **Step 2: Run `npx vitest run`.** Expected: FAIL.
- [ ] **Step 3: Implement the three pages and `DifficultyBars`.**
- [ ] **Step 4: Run `npx vitest run && npm run build`.** Expected: PASS.
- [ ] **Step 5: Commit** with the message "Slots, stats and settings pages".

---

### Task 11: Packaging, README and end-to-end smoke test

**Files:**
- Create: `docker/Dockerfile`, `docker-compose.yml`, `README.md`, `frontend/playwright.config.ts`, `frontend/e2e/smoke.spec.ts`, `frontend/e2e/temple_stub.py`

**Interfaces:**
- `temple_stub.py PORT FIXTURE` serves `FIXTURE` as JSON for any GET path, using `http.server`.

- [ ] **Step 1: Write the Dockerfile and compose file.**
  - **Dockerfile:**
    - stage 1, `node:22-alpine`: `npm ci && npm run build` in `frontend/`
    - stage 2, `python:3.12-slim`:
      - install uv
      - copy `backend/`
      - `uv sync --frozen --no-dev`
      - copy `frontend/dist` to `/app/static`
      - `EXPOSE 8000`
      - `CMD ["uv","run","uvicorn","--factory","cla.api.app:create_default_app","--host","0.0.0.0","--port","8000"]`
  - **Compose:** one service `app`, `build: {context: ., dockerfile: docker/Dockerfile}`, `ports: ["8000:8000"]`, `volumes: ["./data:/data"]`, `restart: unless-stopped`.
  - Add `data/` to `.gitignore`.
- [ ] **Step 2: Write the Playwright config and smoke test.**
  - **Config:** `webServer` starts the Temple stub on 8765 with `backend/tests/fixtures/temple_ok.json`, and the backend on 8000 with:
    - `SHEET_XLSX_PATH=../backend/tests/fixtures/mini_sheet.xlsx`
    - `TEMPLE_BASE_URL=http://127.0.0.1:8765`
    - `DATABASE_PATH` = a temp file
    - `STATIC_DIR=dist`
  - Set `use.launchOptions.executablePath` to `process.env.PW_CHROMIUM_PATH` when it is set (`/opt/pw-browsers/chromium` in the cloud sandbox).
  - **Smoke test:**
    1. home → type `Test Player` → the activities table shows 7 rows and the sync bar reads `Synced`
    2. Slots → tick the override on `Abyssal orphan` → its Source shows `override`
    3. Stats → overall shows `3 /`, since 2 are from Temple and 1 is overridden
- [ ] **Step 3: Run it.** `cd frontend && npm run build && PW_CHROMIUM_PATH=/opt/pw-browsers/chromium npx playwright test --trace off`. Expected: 1 passed.
- [ ] **Step 4: Build the image.** Run `docker build -f docker/Dockerfile .`. Expected: success. If no Docker daemon is available, record that in the task report and leave the step for Task 12.
- [ ] **Step 5: Write the README.** Cover:
  - what the app is, with credit to Main Mukkor and Log Adviser
  - `docker compose up -d`, then open `http://<host>:8000`
  - the environment variable table
  - how Temple sync works, with the setup steps from the sheet's Notes tab paraphrased
  - that there is no auth, so keep it on a private network
  - how to run the tests, including the git-ignored parity file
- [ ] **Step 6: Commit** with the message "Docker packaging, README, e2e smoke test".

---

### Task 12: First live run (with the user, on their server)

This can't run in the build sandbox, which blocks docs.google.com and templeosrs.com.

- [ ] **Step 1:** The user runs `docker compose up -d --build`. Check `GET /api/dataset`. Expected: `active: true`, `version: "v 1.4.2"` or later, `last_attempt.ok: true`. If it fails, take the `error` text and adjust `headers.py` or the parsing.
- [ ] **Step 2:** The user opens their RSN. Expected: the sync bar shows `Synced`.
  - Capture one real Temple response, with `curl` on their server, to confirm the `data.items[].id` and `count` shape and the error payload for a non-existent RSN.
  - If the shape differs, update `fetch_temple_log` and the fixtures. Commit the redacted fixtures only with the user's OK, since they contain their RSN and log.
- [ ] **Step 3:** Spot-check three activities' Sheet method times against the live sheet. Expected: they match to the second.
