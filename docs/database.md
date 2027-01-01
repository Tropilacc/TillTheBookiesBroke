# Database design

TTBB uses one PostgreSQL database, `till_the_bookies_broke`. The
`tracker` schema contains new data. The old GreyhoundMonitor SQLite
database is independent and must not be edited by migrations.

## Data scopes and operating modes

| Mode | Data scope | Public alerts |
| --- | --- | --- |
| LIVE | PRODUCTION | Future live rules, once verified |
| COLLECTION | PRODUCTION | No |
| TEST, real source data | TEST_REAL | No |
| TEST, generated samples | TEST_SAMPLE | No |

A run identifies a tracker session. A run's mode and data scope are
fixed. Every future observation, price, result and alert decision must
reference its data scope and run. Composite foreign keys prevent a test
record from referencing a production identity. The tracker account must
still use the correct run and scope; this is not separate database-role
isolation. Test and production identities can have the same external
keys without overwriting each other.

Production reporting uses the `production_*` views. Additional
normalized tables and reporting views will be added with later migrations.

## Migration 001

- `schema_migrations`: installed schema versions; admin writes only.
- `sources`: shared source registry. Listing is not a connection guarantee.
- `runs`: mode, scope, selected bookmaker, start/end time and status.
- `venues`: canonical code, name and country, unique within each scope.
- `source_venues`: separate identity for each source, racing code and
  venue key. Unknown aliases are retained with a null canonical venue.
  `unmapped_source_venues` is the review queue. Only an administrator
  can approve a mapping at this stage; an owner-only mapping interface
  can be built later.

PostgreSQL stores timestamps as timezone-aware instants. Store UTC
timestamps from providers separately from collection times when available.

## Apply on Windows

Run as the PostgreSQL administrator, never the tracker account. Migration
001 only creates the new schema, tables, views and restricted grants; it
does not touch old data. From PowerShell:

```powershell
& 'C:\Program Files\PostgreSQL\17\bin\psql.exe' -h 127.0.0.1 -U postgres -d till_the_bookies_broke -v ON_ERROR_STOP=1 -f 'C:\TillTheBookiesBroke\app\database\migrations\001_foundation.sql'
```

Enter the administrator password locally, then run:

```powershell
python -m app.database.check_schema
```

Optional integration test: run the same administrator psql command with
`tests/database_foundation.sql` as the input file. It checks scope boundaries,
manual venue mapping permissions, and production reporting, then rolls back
all sample rows. Run it with the tracker stopped.

Migrations are numbered and applied once, by hand, in order. The initial
migration is transactional; repeating it fails safely if already applied.
The tracker role has no schema creation, deletion or mapping approval
permissions. Later migrations will explicitly grant access to their new
objects.

## Migration 002

- `meetings`, `races`, `runners`: canonical racing identities. A meeting has
  a local date, IANA timezone and slot to support split meetings. Scheduled
  start times are facts, not identifiers. Runner numbers are not animal IDs.
- `source_meetings`, `source_races`, `source_runners`: original identities
  from each provider, including unmatched records. Stable keys are scoped
  by their parent source identity; include the date if a provider reuses IDs.
- `meeting_observations`, `race_observations`, `runner_observations`: full
  timestamped history of each observed state, including changed start times
  and scratchings when reported. Additional safe racing attributes can be
  retained in `details` JSON. Never include credentials or account data.
- `unmatched_source_*`: review lists; production views exclude test scopes.

The matcher will only link confident matches after validating source venue,
local date, racing code, meeting slot and race number. Runner matching
must also verify the identity, not just the saddlecloth/box number. At this
stage the tracker may collect unmatched source data but cannot approve
canonical matches. That feature will be implemented separately. The schema
prevents cross-scope links and mismatches with the mapped venue, racing code,
meeting or race. It does not
implement the actual matching algorithm yet.

Each observation gets a UUID on capture, reused during retries. Prices and
results are separate future tables. The source timestamps never overwrite
previous observations. `details` may contain only permitted racing fields.

Apply this migration using the same administrator PowerShell command,
substituting `002_racing_history.sql` for the migration 001 filename. The
optional `tests/database_racing_history.sql` integration test rolls back
its sample data.

## Migration 003

- `market_types`: extensible normalized market registry, including WIN,
  PLACE, EXACTA, QUINELLA, TRIFECTA, FIRST_FOUR and OTHER.
- `source_markets`, `source_selections`, `selection_members`: original
  provider market and selection identities, optional verified runner
  combinations, ordered or unordered according to market type. An unknown
  combination is retained without inventing members. Once a selection is
  priced, membership cannot change; version its source selection key instead.
- `market_snapshots`: one row at each verified observation, even if prices
  are unchanged or the market is suspended. Record collection time, provider
  update time, coverage and status. Write a snapshot and its prices in one
  transaction, with a stable capture UUID for replay. Lock selection IDs in
  consistent order when inserting across multiple selections.
- `price_observations`: immutable, exact numeric decimal odds and separate
  tote dividend amount, currency and unit stake, including the provider's
  original quote and quote timestamp when available. Missing or invalid
  numeric quotes are not invented. Quote variants preserve standard and
  other published types separately.
- `production_price_history`: source, market, selection, snapshot and price
  data excluding both test scopes.

A FULL snapshot describes reported feed coverage, not a proven complete
and actionable exotic market. Do not evaluate any alert before verifying
all combinations, live race status, valid fixed prices, and provider terms.
Never treat a tote dividend as fixed odds. The schema does not place bets.
No provider access or data-redistribution rights are implied by this schema.

Apply migration `003_market_prices.sql` using the same administrator
command. The optional `tests/database_market_prices.sql` test demonstrates
5 → 6 → 4 → 4 history and rolls back the sample data.

## Migration 004

- `result_snapshots`: versioned source result reports with observed and
  published timestamps, reported official status and coverage. Source
  claims are not independently verified. Reference URLs must exclude
  tokens, credentials, account IDs and other private query parameters.
- `runner_results`: finishing positions, ties, DNS, DNF, scratchings,
  disqualifications, times, margins and starting prices when published.
- `result_dividends`, `dividend_members`: source-reported market dividends,
  pools, alternative winning combinations and stake/currency basis. These
  are not actual bet settlements and do not require a source price market.
- `result_verifications`: append-only independent review events, for a mapped
  canonical race. Only an administrator can record a decision at this stage.
  A source reporting its own result as official does not trigger verification.
- `current_verified_results`: latest confirmed decision, excluding disputes
  and revoked decisions. Production views exclude test records.

Insert a result header, positions and dividends in one transaction. Reuse
its capture UUID if replaying a queued write; skip snapshots already
committed rather than re-inserting children. Reviewed snapshots are frozen;
corrections require a fresh report. The verification service will be
implemented separately, after trustworthy official sources are validated.

Apply `004_race_results.sql` using the same administrator command. The
optional `tests/database_race_results.sql` checks result corrections, ties,
verification revocation and permissions, then rolls back all samples.

## Migration 005

- `audit_events`: append-only structured DEBUG, INFO, WARNING, ERROR and
  CRITICAL events. System events may happen before a worker session starts.
- `source_fetches`: append-only request attempt times/status, source,
  safe endpoint label, response size and permitted provenance metadata.
  Observations and snapshots may point to a fetch from the same run/scope.
- `app/telemetry/event_log.py`: durable local daily UTC JSONL files in
  `logs/audit/`, with one file per writing instance. Only approved,
  typed metadata may be logged. Never pass raw responses, exception text,
  private URLs, credentials or account information.
- `app/telemetry/database_sink.py`: idempotent replay from local logs.
  A file offset is advanced only after database commit. If disconnected,
  the caller retries later. Lost offsets can be replayed without duplicate
  event IDs. One designated worker should sync files periodically. Local
  files are retained; archive/back-up policy is a separate future step.

Apply `005_audit_provenance.sql`, then run `python -m app.telemetry.check`.
The check creates one explicitly marked TEST_SAMPLE audit event and
verifies it in PostgreSQL. The general runtime and source adapters have
not yet been wired into these utilities. Existing controller output logs
remain in `logs/` separately.

## Next migrations

Alert decisions and delivery events, and durable recovery queues for racing data. Keep legacy history
separate from these tables. The project does not yet collect racing data.
