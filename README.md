# beep-job-feed-backend

Backend track of the BEEP job-feed hiring task. Started from the `job-feed-starter` practice repo.

## What it is

A small job feed service: `jobfeed/feed.py` cleans `data/jobs.json` (325 fictional posts) into a deduplicated, fresher-filterable feed, and `app.py` exposes it over a tiny stdlib-only HTTP API.

## Requirements

- Python 3.8+
- No runtime dependencies (standard library only)

## Setup + tests

```
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash; use .venv/bin/activate on macOS/Linux
pip install pytest
pytest -q
```

## Run locally

```
python app.py
```

Listens on `0.0.0.0:$PORT` (default `8000`). Set `PORT` to change it.

## API

- `GET /` - service info
- `GET /health` - `{"status": "ok", "jobs_loaded": <int>}`
- `GET /jobs` - query params:
  - `city` - city name, case-insensitive, aliases applied (e.g. `bangalore` -> `Bengaluru`)
  - `q` - case-insensitive substring match on title
  - `fresher_only` - `true`/`false`/`1`/`0`/`yes`/`no` (default `true`)

Response is a JSON array sorted newest (`posted_on`) first, with an `X-Total-Count` header. Errors (`400`/`404`/`405`) are JSON bodies, e.g. `{"error": "..."}`.

Example:
```
$ curl -s -i "http://127.0.0.1:8000/jobs?city=Pune&q=analyst"
HTTP/1.0 200 OK
Content-Type: application/json; charset=utf-8
Content-Length: 172
Access-Control-Allow-Origin: *
X-Total-Count: 1

[{"id": "J156", "title": "Data Analyst", "company": "Acme Labs", "city": "Pune", "experience": "0-2 yrs", "posted_on": "2026-11-13", "url": "https://jobs.example.com/156"}]
```

## search() usage

```python
from jobfeed.feed import load, search

jobs = load()
results = search(jobs, city="Pune", role_contains="analyst", fresher_only=True)
```

## Deploy (Render)

Runtime Python 3 (pinned via `.python-version`), build `pip install -r requirements.txt`, start `python app.py`, health check `/health`, plan Free.

- `render.yaml` is included, so this can be deployed as a Blueprint.
- Free instances sleep after inactivity, so the first request can take ~30-60 s.

## Live URL

Live API: https://beep-job-feed-backend-c9lw.onrender.com
Example: https://beep-job-feed-backend-c9lw.onrender.com/jobs?city=Pune&q=analyst
Hosted on Render's free plan; the first request after idle can take ~30-60 s.

## Project layout

```
jobfeed/feed.py          load/clean/filter/search logic
app.py                   stdlib http.server API
data/jobs.json           sample dataset
tests/test_feed.py       supplied tests (unmodified)
tests/test_search_api.py tests for search() and the API
NOTES.md                 what broke, what changed
```
