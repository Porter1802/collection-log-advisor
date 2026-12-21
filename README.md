# Collection Log Advisor

A self-hosted web app that helps you decide what to do next in Old School RuneScape, based on your collection log and the **Log Adviser** planning sheet.

- **Tonight**: say how long you've got and get three suggestions: the activity with the most new slots, a slot most players have and you don't, and a rare one that's quick to get. Reroll, pin as a goal, or say "not interested".
- **Chase**: every missing slot sorted by how many players have it and how long it should take you.
- **Activities**, **Log**, **Progress** and **Friends**: the full ranked table, your log by section, new slots over time, and a comparison with another player.

Suggestions skip activities you've hidden, ones the sheet's author advises against, and ones you don't have the level or quest for. Those requirements are a hand-checked list (`backend/cla/requirements.json`) that doesn't cover everything: an activity that isn't listed is never held back.

All reference data comes from [Log Adviser by Main Mukkor](https://docs.google.com/spreadsheets/d/1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE). Credit for the sheet and its numbers goes to Main Mukkor. The sheet is public and is not copied into this repository; the app downloads it at runtime and keeps versioned snapshots. Player collection logs come from [TempleOSRS](https://templeosrs.com). The share of players who have each slot, item names, log sections and prices come from the [OSRS Wiki](https://oldschool.runescape.wiki) (CC BY-NC-SA 3.0), and item icons from RuneLite's public cache. None of it is copied into this repository. The last good copy of each is cached, so the app keeps working when a source is down.

The wiki's percentages are estimates from players who use WikiSync, and the newest slots have none yet (shown as "Unknown").

## Run it

```
docker compose up -d
```

Then open `http://<host>:8000`. Data (SQLite) is stored in `./data`.

The container runs as root. `./data` is created by Docker if missing and must be writable by the container.

Two variables change where it listens and stores data, without editing `docker-compose.yml`:

| Variable | Default | Meaning |
|---|---|---|
| `CLA_PORT` | `8000` | Host port published for the app |
| `CLA_DATA` | `./data` | Host directory mounted at `/data` (use an absolute path when deployed from Portainer) |

`docker compose up` always rebuilds the image from the current source (`pull_policy: build`).

### Portainer (Git repository stack)

Stacks → Add stack → Repository: repository URL `https://github.com/Porter1802/collection-log-advisor`, reference
`refs/heads/main`, compose path `docker-compose.yml`. Under environment variables set `CLA_PORT` (a free host port) and
`CLA_DATA` (an absolute host path, e.g. `/srv/clog/data`). Turn on GitOps updates to redeploy when `main` changes; each
redeploy rebuilds the image.

## Configuration

Set these environment variables on the `app` service (for example under `environment:` in `docker-compose.yml`).

| Variable | Default | Meaning |
| --- | --- | --- |
| `SHEET_ID` | `1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE` | Google Sheet to import |
| `SHEET_REFRESH_CRON` | `0 4 * * *` | When to re-download the sheet (cron, evaluated in UTC regardless of the container's `TZ`) |
| `TEMPLE_CACHE_MINUTES` | `15` | How long a player's Temple log counts as fresh (0 or more) |
| `TEMPLE_COOLDOWN_SECONDS` | `60` | Minimum gap between Temple requests for one RSN (10 or more) |
| `DATABASE_PATH` | `/data/app.db` | SQLite file; its parent directory is created if missing |
| `DATASET_KEEP` | `5` | Number of sheet snapshots to keep (1 or more) |
| `SHEET_XLSX_PATH` | unset | Read this local xlsx instead of Google (offline use, tests) |
| `TEMPLE_BASE_URL` | `https://templeosrs.com` | Temple API base URL |
| `STATIC_DIR` | `/app/static` | Directory of the built frontend |
| `REFERENCE_ENABLED` | `true` | Fetch wiki data, prices and icons. `false` makes no requests to those sites; Catch-up and Rare then stay empty |

Outbound hosts: `docs.google.com` (sheet), `templeosrs.com` (logs, levels), `oldschool.runescape.wiki` (once a day), `prices.runescape.wiki` (every 6 hours) and `static.runelite.net` (each icon once, about 1,700 small files saved next to the database). Until an icon is saved, your browser loads it from RuneLite directly.

## Temple sync

The app reads your collection log from TempleOSRS. To make it available, install the TempleOSRS plugin in RuneLite, enable its collection log sync, and open your collection log in-game so it uploads. Then open your RSN in the app; it syncs when you open the page, and "Sync now" forces a refresh (subject to the cooldown). If Temple is unreachable the app shows the last cached log. You can also tick slots yourself on the Log page.

Skill levels and raid or clue counts come from Temple too, and shorten the estimate for slots that need a set number of completions. For anything else, open the activity and type how many you've done.

## Security

There is no authentication: anyone who can reach the app can edit any RSN's overrides and settings. Keep it on a private network or behind your own reverse proxy.

## Limits

- RSNs must be 1-12 characters: letters, digits, spaces, `_` or `-`. Anything else is rejected with a 422 before a profile is created.
- At most 4 TempleOSRS fetches run at the same time. Opening a page while all slots are busy simply doesn't start a sync; "Sync now" gets a 429 "Sync busy, try again shortly".
- `POST /api/dataset/refresh` (and the "Refresh sheet" button) is limited to one attempt every 5 minutes; inside that window it returns 429.
- Every state-changing API request (POST, PUT, DELETE under `/api`) must carry the header `X-Requested-With: cla`, otherwise it gets 403. The bundled frontend sends it; add it to any script that calls the API, for example `curl -X POST -H 'X-Requested-With: cla' http://localhost:8000/api/dataset/refresh`.

## Run locally (dev)

Backend (the SQLite directory is created if it does not exist):

```
cd backend
DATABASE_PATH=./data/app.db uv run uvicorn --factory cla.api.app:create_default_app --port 8000 --reload
```

Frontend, in a second terminal (Vite proxies `/api` to port 8000):

```
cd frontend && npm ci && npm run dev
```

Open the URL Vite prints (usually `http://localhost:5173`). Set `SHEET_XLSX_PATH=../backend/tests/fixtures/mini_sheet.xlsx` on the backend to work offline.

## Development and tests

Backend (Python 3.12+, [uv](https://docs.astral.sh/uv/)):

```
cd backend && uv run pytest -q
```

Frontend:

```
cd frontend && npm ci && npx vitest run
```

End-to-end smoke test (set `E2E_APP_PORT` / `E2E_TEMPLE_PORT` to change the default ports 8000 / 8765, and `E2E_PYTHON` if Python isn't called `python3`; needs a built frontend and a Chromium; uses the mini fixture sheet and a Temple stub, no network):

```
cd frontend && npm run build && PW_CHROMIUM_PATH=/path/to/chromium npx playwright test --trace off
```

Parity tests compare the engine against the full sheet export, which is not committed. To run them, download the sheet as xlsx and save it as `backend/tests/fixtures/local/full_sheet.xlsx` (this directory is git-ignored), or point `CLA_FULL_SHEET_XLSX` at it; without it those tests are skipped. `backend/tests/fixtures/build_mini_sheet.py` generates the committed `mini_sheet.xlsx` from that file.
