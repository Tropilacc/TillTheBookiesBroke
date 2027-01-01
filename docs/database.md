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

## Next migrations

Races and source-specific race/runner identities; markets and selections;
append-only price observations; results and raw-source provenance;
alert/audit events and durable recovery queues. Keep legacy history
separate from these tables. The project does not yet collect racing data.
