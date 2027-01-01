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
