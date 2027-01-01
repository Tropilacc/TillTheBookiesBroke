# Till the Bookies Broke

A racing market tracking project. **Development setup only**: fictional sample collection is available; no live racing collection or alerting is enabled yet.

## Run the Discord controller on Windows

1. Ensure the project's Python virtual environment exists and dependencies are installed.
2. Set up a local `.env` using the names in `.env.example`. Never commit your actual token or IDs.
3. Double-click `StartTTBB.bat`. Select **Start Discord**.
4. Use the pinned dashboard in your private control channel. If it has not been created, use `/panel` once.
5. Use **Stop Discord** to shut down. Minimise the launcher to keep it running; closing requests a stop.

The launcher controls the Discord controller. Select a bookmaker, TEST and SAMPLE on the private dashboard, then press Start for one finite fictional sample. A successful run updates the panel with verified prices, results and audit sync. Stop and Restart are intentionally disabled until the continuous race worker is implemented. No real-data modes can start. See [sample collection](docs/sample_collection.md). The PostgreSQL connection can be checked independently.

## Project layout

- `app/discord_bot/` - authentication, Discord commands and dashboard.
- `app/database/` - PostgreSQL connection and health check.
- `app/gui/` - Windows launcher and controller process management.
- `tests/` - tests that do not need Discord credentials.
- `assets/` - branding.

## Check the PostgreSQL connection

Install PostgreSQL locally and create a dedicated, non-superuser application account and database. Fill in the `DB_` settings in the private `.env` file. Do not use the PostgreSQL administrator account for the tracker.

From the project directory, with the virtual environment active, run `python -m app.database.check`. It verifies the account, database and a read-only query; it does not create tables or change data. No password is printed.

## Database foundation

See [database design and migration instructions](docs/database.md). The schema uses separate production, real-data test and sample-data test scopes in one database. Apply numbered migrations as the PostgreSQL administrator, not the tracker account.

## Development and logging

Use the `development` branch for changes. Keep `main` for tested releases.

Run `python -m unittest discover -s tests -v` to run offline tests. The launcher saves controller output in the local ignored `logs/` folder. Private settings and runtime data stay off GitHub.
