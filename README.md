# Motorsport Calendar Dashboard

Personal dashboard of Formula 1 and MotoGP race weekends in a calendar view, with every time
shown in Europe/Rome. Built as a small, testable ETL pipeline:
connectors → raw storage → normalize → validate → SQLite → FastAPI → FullCalendar.

> Work in progress: milestone M1 (project skeleton, Event schema, F1 connector).
> The full README (architecture diagram, run instructions, adding a series) arrives in M6.

## Quick start (dev)

```bash
make install   # creates .venv and installs the package + dev tools
make test      # runs the tests against recorded fixtures (no network)
make check     # lint + typecheck + tests
```

## Data sources

- **Formula 1**: [Jolpica-F1 API](https://github.com/jolpica/jolpica-f1) (successor of Ergast).
  Data licensed CC BY-NC-SA 4.0. Thanks to the volunteers who run it.
- **MotoGP**: the public, undocumented backend of motogp.com (`api.motogp.pulselive.com`).
  Personal, non-commercial use only. See [docs/sources.md](docs/sources.md).
