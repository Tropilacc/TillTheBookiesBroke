# Sample collection

Run from the project root with the TTBB virtual environment active:

```powershell
python -m app.racing.sample_collector --bookmaker TAB
```

This is a finite smoke test, not a real-time tracker session. It generates one
four-runner fictional race for each racing code. Select TAB, SPORTSBET,
LADBROKES or BET365 to label the simulated source.

- Every row is isolated in TEST_SAMPLE. No bookmaker account or network feed
  is accessed, and no Discord alert or wager is made.
- Each run creates new source identities. No manual mappings are required for
  sample identities. Never map fictional venues to real venues.
- Each race captures four prices for all four runners, including an unchanged
  observation. The first runner's sequence is 5.00, 6.00, 4.00, 4.00.
- A closed market and two fictional result versions are recorded. Neither
  result is independently verified.
- Source timestamps simulate a historical timeline; observations are timestamped
  when the sample is actually collected.
- Verification checks the current run, its price history and production views.
- The session is committed before logging begins. The sample data and completion
  status are committed together; errors roll back those writes and attempt to
  mark the session failed. Audit events are retained locally and replayed into
  PostgreSQL. Use only one audit sync worker at a time.

Expected output: 9 race observations, 12 runner observations, 15 market
snapshots, 48 price observations and 6 result snapshots. Production isolation
must report OK.

No database migration is required beyond version 5. The private Discord dashboard can also run the same finite test with TEST, SAMPLE
and a bookmaker selected. Start locks selections until completion and then shows
the verified run, counts and audit sync. Stop/Restart remain disabled until the
continuous worker is implemented. No live collection is enabled.
