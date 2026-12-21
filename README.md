# Collection Log Advisor

A self-hosted web app that reproduces the **Log Adviser** collection-log planning sheet for Old School RuneScape, per player (RSN). It shows which activities are worth doing next, per-slot completion, and overall progress.

All reference data comes from [Log Adviser by Main Mukkor](https://docs.google.com/spreadsheets/d/1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE). Credit for the sheet and its numbers goes to Main Mukkor. The sheet is public and is not copied into this repository; the app downloads it at runtime and keeps versioned snapshots. Player collection logs come from [TempleOSRS](https://templeosrs.com). The last good copy of each is cached, so the app keeps working when either source is down.

## Run it

```
docker compose up -d
```

Then open `http://<host>:8000`. Data (SQLite) is stored in `./data`.

The container runs as root. `./data` is created by Docker if missing and must be writable by the container.

## Configuration

Set these environment variables on the `app` service (for example under `environment:` in `docker-compose.yml`).

| Variable | Default | Meaning |
| --- | --- | --- |
| `SHEET_ID` | `1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE` | Google Sheet to import |
| `SHEET_REFRESH_CRON` | `0 4 * * *` | When to re-download the sheet (cron, server time) |
| `TEMPLE_CACHE_MINUTES` | `15` | How long a player's Temple log counts as fresh |
| `TEMPLE_COOLDOWN_SECONDS` | `60` | Minimum gap between Temple requests for one RSN |
| `DATABASE_PATH` | `/data/app.db` | SQLite file |
| `DATASET_KEEP` | `5` | Number of sheet snapshots to keep |
| `SHEET_XLSX_PATH` | unset | Read this local xlsx instead of Google (offline use, tests) |
| `TEMPLE_BASE_URL` | `https://templeosrs.com` | Temple API base URL |
| `STATIC_DIR` | `/app/static` | Directory of the built frontend |

## Temple sync

The app reads your collection log from TempleOSRS. To make it available, install the TempleOSRS plugin in RuneLite, enable its collection log sync, and open your collection log in-game so it uploads. Then open your RSN in the app; it syncs when you open the page, and "Sync now" forces a refresh (subject to the cooldown). If Temple is unreachable the app shows the last cached log. You can also tick slots manually on the Slots page.

## Security

There is no authentication: anyone who can reach the app can edit any RSN's overrides and settings. Keep it on a private network or behind your own reverse proxy.

## Development and tests

Backend (Python 3.12+, [uv](https://docs.astral.sh/uv/)):

```
cd backend && uv run pytest -q
```

Frontend:

```
cd frontend && npm ci && npx vitest run
```

End-to-end smoke test (set `E2E_APP_PORT` / `E2E_TEMPLE_PORT` to change the default ports 8000 / 8765; needs a built frontend and a Chromium; uses the mini fixture sheet and a Temple stub, no network):

```
cd frontend && npm run build && PW_CHROMIUM_PATH=/path/to/chromium npx playwright test --trace off
```

Parity tests compare the engine against the full sheet export, which is not committed. To run them, download the sheet as xlsx and save it as `backend/tests/fixtures/local/full_sheet.xlsx` (this directory is git-ignored), or point `CLA_FULL_SHEET_XLSX` at it; without it those tests are skipped. `backend/tests/fixtures/build_mini_sheet.py` generates the committed `mini_sheet.xlsx` from that file.
