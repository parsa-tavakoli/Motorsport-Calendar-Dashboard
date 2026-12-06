# Data sources

Findings from real requests made on 2026-12-06/07. Field names below come from inspecting
actual responses, not from guesses.

## Formula 1: Jolpica-F1

- **Docs / terms:** <https://github.com/jolpica/jolpica-f1> (`TERMS.md`, `docs/rate_limits.md`)
- **Licence:** data is CC BY-NC-SA 4.0 (attribution, non-commercial, share-alike).
  Reselling or proxying the data for money is explicitly prohibited.
- **Rate limits (unauthenticated):** 4 requests/second burst, 500 requests/hour.
  The maintainers say these *will decrease*, so we cache aggressively.
- **Caching headers:** responses come through Cloudflare with `cache-control: max-age=600`
  and a `last-modified` header (stored as `Event.source_updated_at`).

### Endpoint used

`GET https://api.jolpi.ca/ergast/f1/{season}.json?limit=100&offset=0`

Paginated via `MRData.total` / `limit` / `offset` (default limit is 30; a season has 23-24
races, so `limit=100` means **one request per season**).

```json
{"MRData": {"series": "f1", "limit": "30", "offset": "0", "total": "23",
  "RaceTable": {"season": "2026", "Races": [
    {"season": "2026", "round": "2", "raceName": "Chinese Grand Prix",
     "url": "https://en.wikipedia.org/wiki/2026_Chinese_Grand_Prix",
     "Circuit": {"circuitId": "shanghai", "circuitName": "Shanghai International Circuit",
                 "Location": {"lat": "31.3389", "long": "121.22",
                              "locality": "Shanghai", "country": "China"}},
     "date": "2026-03-15", "time": "07:00:00Z",
     "FirstPractice":    {"date": "2026-03-13", "time": "03:30:00Z"},
     "SprintQualifying": {"date": "2026-03-13", "time": "07:30:00Z"},
     "Sprint":           {"date": "2026-03-14", "time": "03:00:00Z"},
     "Qualifying":       {"date": "2026-03-14", "time": "07:00:00Z"}}]}}}
```

### Observations

| Observation | How we handle it |
|---|---|
| The race time is on the race object itself (`date`/`time`), other sessions are nested objects | Normalizer emits a `race` event from the top level |
| Regular weekends: `FirstPractice`, `SecondPractice`, `ThirdPractice`, `Qualifying` | → `fp1`, `fp2`, `fp3`, `qualifying` |
| Sprint weekends: `FirstPractice`, `SprintQualifying`, `Sprint`, `Qualifying` (no FP2/FP3) | → `fp1`, `sprint_qualifying`, `sprint`, `qualifying` |
| 2023 used `SprintShootout` | Mapped to `sprint_qualifying` |
| All times are UTC (`Z` suffix) | Parsed as aware UTC datetimes |
| No end times, no session status | `end_utc = null`, `status = scheduled`; frontend uses default durations |
| A date can appear without a time (TBC) | Stored as an `all_day` event, not dropped |
| An unpublished season returns `total: "0"` and `Races: []` (2027, as of Dec 2026) | Valid empty result, not an error |

## MotoGP: pulselive (motogp.com backend)

To be documented in milestone M2.
