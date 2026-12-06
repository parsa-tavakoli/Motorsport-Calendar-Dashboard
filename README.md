# Motorsport Calendar Dashboard

A personal dashboard that shows the race weekends of my favourite motorsport series in a
calendar, with every session time converted to my timezone (Europe/Rome).

It is also a portfolio project. The goal is not just "it works": it is built as a small but
properly structured **ETL pipeline**, with typed data contracts, raw-data archiving, tests
against recorded API responses, and a connector design where adding a new series is a local
change.

> **Status: in progress, milestone 1 of 6 done.**
> The Formula 1 data pipeline works end to end and is tested. MotoGP, storage, the API and
> the calendar UI are next. See the [roadmap](#roadmap).

---

## Features

**Available now (M1)**

- Fetches the full Formula 1 season schedule from the Jolpica-F1 API in a single request
- Maps it to one shared, validated `Event` schema (practice, sprint qualifying, sprint,
  qualifying, race)
- Stores every time in UTC; converts to any IANA timezone, DST-correct, only for display
- Archives every raw API response unchanged, so data can be reprocessed after a mapping fix
- Polite HTTP client: descriptive User-Agent, timeouts, rate limiting, retries with backoff

**Planned for v1**

- MotoGP (with Moto2/Moto3 as a config switch)
- SQLite storage, ingestion CLI and per-source health tracking
- FastAPI backend (`/api/events`, `/api/series`, `/api/health`, `/api/refresh`)
- FullCalendar frontend: month, week and list views, colours per series, series toggles,
  "races only" filter, event details, a countdown to the next session, dark mode

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        J[Jolpica-F1 API]
        M[MotoGP pulselive API]
    end

    subgraph Pipeline["Ingestion pipeline"]
        C[connectors/<br/>fetch raw only]
        R[(raw store<br/>timestamped JSON)]
        N[normalize/<br/>raw → Event]
        V[validate/<br/>schema + sanity checks]
    end

    DB[(SQLite<br/>normalized events)]
    API[FastAPI<br/>JSON API]
    UI[FullCalendar<br/>static frontend]
    S[scheduler<br/>cron + CLI]

    J --> C
    M --> C
    C --> R
    R --> N
    N --> V
    V --> DB
    DB --> API
    API --> UI
    S -. triggers .-> C

    classDef done fill:#d1fae5,stroke:#059669,color:#064e3b
    classDef todo fill:#f3f4f6,stroke:#9ca3af,color:#374151,stroke-dasharray:4 3
    class J,C,R,N done
    class M,V,DB,API,UI,S todo
```

Green parts are implemented; dashed parts are planned.

### Key design decisions

| Decision | Why |
|---|---|
| **Fetch and normalize are separate steps** | Raw responses are archived unchanged. If a mapping bug is found later, the normalizer is fixed and re-run over the archive, with no re-fetching from volunteer-run APIs. |
| **Normalizers are pure functions** (no network, no clock) | Deterministic output, so they can be unit-tested with recorded fixtures. |
| **Store UTC, convert at the edge** | One unambiguous representation in storage; timezone and DST logic lives only in the presentation layer. Naive datetimes are rejected by the schema. |
| **Deterministic event IDs**: `sha1(series\|season\|round\|session_key)[:16]` | Re-ingestion upserts the same row instead of duplicating it. `session_key` (not session type) keeps MotoGP Q1 and Q2 distinct even though both are "qualifying". |
| **Connector registry + per-connector options model** | A new series is one class plus one `config.yaml` entry. The rest of the pipeline never imports a specific connector. |
| **Config validated by pydantic** | A typo, an unknown timezone or a bad colour fails at startup with a clear message. |
| **Hand-rolled retry/backoff** (~30 lines) | The policy is explicit and testable: sleep and clock are injectable, so retry tests run instantly. |

---

## Project structure

```
src/motorsport_calendar/
├── config.py              # typed config loaded from config.yaml
├── models.py              # Event schema, SessionType, SessionStatus
├── ids.py                 # deterministic event IDs
├── timeutil.py            # strict timestamp parsing, UTC ↔ local conversion
├── http.py                # shared polite HTTP client
├── raw_store.py           # append-only archive of raw API snapshots
├── connectors/
│   ├── base.py            # BaseConnector contract + RawSnapshot
│   ├── registry.py        # connector name → class
│   └── f1_jolpica.py      # Formula 1 connector
└── normalize/
    └── f1.py              # Jolpica raw JSON → list[Event]
tests/
├── fixtures/              # recorded API responses (no network in tests)
└── test_*.py
docs/sources.md            # what each API actually returns, and its quirks
config.yaml                # series, colours, timezone, HTTP settings
Motorsport Series Master List.xlsx   # reference list of ~300 series, candidates for future connectors
```

---

## Getting started

Requires **Python 3.11+**.

```bash
git clone git@github.com:parsa-tavakoli/Motorsport-Calendar-Dashboard.git
cd Motorsport-Calendar-Dashboard
make install      # creates .venv and installs the package with dev tools
make check        # lint + type check + tests
```

| Command | What it does |
|---|---|
| `make install` | Create `.venv` and install the package in editable mode with dev tools |
| `make test` | Run the test suite (uses recorded fixtures, never calls the real APIs) |
| `make lint` | `ruff check` + format check |
| `make format` | Auto-format and fix lint issues |
| `make typecheck` | `mypy --strict` |
| `make check` | All of the above |

`make ingest` and `make run` will be added with storage (M3) and the API (M4).

### Configuration

Everything lives in [`config.yaml`](config.yaml): timezone, data directory, refresh interval,
HTTP settings, and one entry per series (enabled flag, display name, colour, connector and its
options).

Before fetching real data, fill in the contact placeholders in `http.user_agent`. To keep
personal details out of git, copy the file to `config.local.yaml` (gitignored) and point the
app at it:

```bash
export MSC_CONFIG=config.local.yaml
```

---

## Adding a new series

1. Write a connector in `src/motorsport_calendar/connectors/` that subclasses `BaseConnector`,
   implements `fetch_raw(season)` (return responses unchanged) and `normalize(snapshot)`
   (return `list[Event]`), and is decorated with `@register`.
2. Put the mapping logic in `src/motorsport_calendar/normalize/<series>.py` as a pure function.
3. Import the module in `connectors/__init__.py` so it registers.
4. Add an entry to `config.yaml` with the connector name, colour and options.
5. Record a real response under `tests/fixtures/<series>/` and test the normalizer against it.

Nothing else in the pipeline, API or frontend needs to change.

---

## Testing

Tests never touch the network: HTTP is mocked with [respx](https://lundberg.github.io/respx/)
and normalizers run against responses recorded from the real APIs. Highlights:

- **Timezone and DST:** both 2026 European clock changes, plus the real 2026 Japanese Grand
  Prix weekend, which crosses the March change (qualifying in CET, race in CEST).
- **HTTP behaviour:** retries on network errors, 429 and 5xx, `Retry-After`, giving up after
  the retry limit, no retry on 404, pagination, and per-host request spacing.
- **Normalizer edge cases:** sprint vs regular weekends, an unpublished season, sessions with
  no announced time, legacy session names, and unknown session types.
- **IDs:** determinism, distinct IDs for sessions sharing a type, and a pinned value that
  catches accidental changes to the ID format.

---

## Roadmap

- [x] **M1**: project skeleton, config, Event schema, F1 connector, normalizer and tests
- [ ] **M2**: MotoGP connector, normalizer and tests
- [ ] **M3**: SQLite storage, ingestion CLI, validation and health tracking
- [ ] **M4**: FastAPI backend
- [ ] **M5**: FullCalendar frontend
- [ ] **M6**: scheduler, final README, polish, optional Dockerfile

Later: more series (Formula E, F2/F3, WEC, ...) using the list in
`Motorsport Series Master List.xlsx`.

---

## Data sources and credits

- **Formula 1**: [Jolpica-F1 API](https://github.com/jolpica/jolpica-f1), the community-run
  successor of the Ergast API. Data licensed
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). It is run by
  volunteers, so this project caches aggressively and stays well under the rate limits.
- **MotoGP**: the public but undocumented backend of motogp.com
  (`api.motogp.pulselive.com`). Used for personal, non-commercial purposes only.

Details of each API, including real response shapes and quirks, are in
[`docs/sources.md`](docs/sources.md).

This is an unofficial personal project and is not affiliated with Formula 1, the FIA,
MotoGP or Dorna. Raw API data and the database are never committed to this repository.

---

## License

The code is released under the [MIT License](LICENSE).

This covers the code only, not the data. Formula 1 data from Jolpica, including the recorded
test fixtures, remains under CC BY-NC-SA 4.0, and MotoGP data belongs to its owners.
