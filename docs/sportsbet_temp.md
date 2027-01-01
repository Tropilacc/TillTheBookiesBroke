# Sportsbet_TEMP (temporary source)

- Permanent source: `SPORTSBET` (Sportsbet).
- Temporary source: `SPORTSBET_TEMP` (Sportsbet_TEMP).
- Both are separate database identities. Do not rename or merge them.
- Retiring the temporary adapter must not delete its source or historical records.

## Initial diagnostic stage

The old GreyhoundMonitor parser read the race page's preloaded JSON. The new
`app/bookmakers/sportsbet_temp.py` module reuses that structure without the
legacy SQLite connection, alert evaluation, or network requests. It accepts an
authorised saved race page, and emits a read-only diagnostic summary. There is
no live source adapter or Discord integration yet.

The parser preserves source runner keys, available win/place/opening odds,
reported scratchings, raw recent fluctuations and results. It does not infer
that a race is open or result is official from the time or an incomplete row.
Missing data is reported; pre-race fixed exotic coverage is not verified.
Greyhound class 4 is known from the legacy implementation; other racing codes
must be independently verified against authorised examples.

## Test

From the project root:

```powershell
python -m unittest discover -s tests -p test_sportsbet_temp.py -v
```

These tests use fictional data only. A separate PostgreSQL migration 006
registers the temporary identity. It does not enable live access,
automated requests, collection or Discord alerts.

Before network collection: verify permitted access, request limits, and
data retention rights. Do not bypass access controls, use betting account
credentials or publish bookmaker data without the applicable permission.

## Rendered-page diagnostic

A real saved public greyhound page had empty preloaded event data. A
user-supplied rendered runner card instead contained a stable outcome ID,
runner name, and separate fixed win and place price columns.

`sportsbet_temp_rendered.py` reads the rendered greyhound runner cards from
a locally saved HTML fragment for diagnostic purposes. It never requests
a page or clicks a betting control. To test, copy the outer HTML of the
runner card using the browser's Elements panel and save it locally as
`data/sportsbet_rendered.html` (ignored by Git). Run:

```powershell
python -m app.bookmakers.sportsbet_temp_rendered --html data/sportsbet_rendered.html
```

The result is not a race or a complete field. The observed win/place column
mapping is limited to this layout. A full rendered greyhound racecard also verifies the Win Fixed and Place
Fixed headers and the displayed Open, Fluc 1 and Fluc 2 labels. The parser
preserves those three published slots without assuming when the fluctuations
occurred. It distinguishes explicitly scratched runners and vacant boxes
and will not report actionable prices for either. Partial snippets can
diagnose fixed prices but do not establish the opening-price slot.
Race identity, exact start timestamp, field completeness, other racing
codes, market status and exotic markets remain unverified. No live collection, database writes or
alerts are enabled. Test fixture markup is fictional; do not commit actual
bookmaker HTML or account details.

A locally captured full rendered page can be tested using the same command.
Copy the rendered page via the browser Elements panel while signed out;
do not upload full pages to GitHub. No source history is fabricated from
a single capture. The collector must separately timestamp each actual
observation, retaining all observed changes.

## Private TEST_REAL import

Migration 007 adds independent append-only staging tables
`tracker.rendered_racecard_imports` and `tracker.rendered_racecard_entries`.
No fabricated meeting ID is needed: the selected public race tab must
match the supplied greyhound race URL, and the visible race-number header
must agree. Venue, race name/number, distance and track condition are
retained. The displayed clock is stored as text, not a scheduled start.
Ingest time is recorded; capture time is unknown. Each reported price slot
is stored independently, and scratched/vacant rows retain no prices.

```powershell
python -m app.bookmakers.sportsbet_temp_import --html data/sportsbet_rendered.html --race-url 'https://www.sportsbet.com.au/greyhound-racing/example-region/example-venue/race-1-123'
```

Run with the real URL of the manually captured page. Identical file bytes
from a repeated import are deduplicated atomically by a SHA-256 digest.
Only the selected metadata, runner fields and prices are stored; the
original HTML, personal information, and credentials are not stored.
These test imports cannot enter production views or trigger alerts.
They are not a replacement for authorised live data collection. No
HTTP fetch is fabricated in the source-fetch history.


## Offline schedule discovery (all three racing codes)

A signed-out desktop rendered copy of the schedule may be saved locally
as `data/sportsbet_schedule.html` (copy the top-level HTML element from
DevTools Elements rather than the initial page source).

```powershell
python -m app.bookmakers.sportsbet_temp_schedule --html data/sportsbet_schedule.html
```

Add `--list` to print the discovered race links alongside the summary.
The parser reads the racing schedule tables only, not the Next to Jump
carousel. It verifies the meeting path, racing code, race number and
source race key against the schedule column. Numbered titles must agree;
overseas clock-prefixed titles are accepted only with a matching column.
The parser retains the meeting name, displayed country/region,
race title, status text and fixed odds icon. Closed, abandoned, result,
clock/countdown, overdue negative countdown and unknown labels are distinguished as observations.
None of these are confirmation of race start, official results, or
available prices. Clock and countdown text are not converted into UTC
timestamps, and the date and completeness of a saved capture are not
assumed. A venue URL plus race number is not unique across schedule rows.
Distinct source race IDs are retained, grouped by capture-local row IDs.
The CLI flags venue paths repeated across rows for conservative future
mapping; a row ID is not a lasting provider meeting ID. Identity conflicts
within a row or across identical source race IDs are rejected.
This module makes no network requests and writes no live data or alerts.
Fixtures in the tests use fictional race data.

## Private schedule import (migration 008)

```powershell
python -m app.bookmakers.sportsbet_temp_schedule_import --html data/sportsbet_schedule.html
```

After applying migration 008, this imports the same locally saved file
into `tracker.rendered_schedule_imports` and
`tracker.rendered_schedule_entries`. All three racing codes are supported.
Each capture retains its own row grouping, status text, icon indicator and
source race keys. Identical file bytes reuse the original import; changed
captures are separate historical observations. The import is atomic:
a failed validation rolls back the entire new test run and its entries.
The capture timestamp remains NULL; only the database import time is known.
These are TEST_REAL observations, not canonical meetings, official results,
verified schedules or live prices. Production views are untouched. No
HTTP fetch, live data requests or notifications are performed. Raw HTML
is not stored or committed. Refer to the matching source race key when
reviewing independently captured racecards, not the capture-local row ID.

## Read-only schedule and racecard links (migration 009)

```powershell
python -m app.bookmakers.sportsbet_temp_coverage
```

Defaults to the most recently imported schedule. Use `--import-id UUID`
to choose a particular capture; `--list` includes races without a saved
racecard. The database exposes `tracker.rendered_schedule_racecard_links`
(one candidate per pair of captures sharing source and race key) and
`tracker.rendered_schedule_coverage` (one row per saved schedule entry).
Only matching code, race number and exact race URL corroborate a source
ID. Conflicting candidates are flagged, not merged. Any matching capture
with a reported win or place price counts as having some prices; it does
not imply all runners, prices or markets were captured. No timestamps
are inferred, no racecard is substituted for a different race and no
production data or live alerts are enabled.
