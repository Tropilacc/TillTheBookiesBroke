# Till the Bookies Broke

A racing market tracking project. **Development setup only**: no live racing collection or alerting is enabled yet.

## Run the Discord controller on Windows

1. Ensure the project's Python virtual environment exists and dependencies are installed.
2. Set up a local `.env` using the names in `.env.example`. Never commit your actual token or IDs.
3. Double-click `StartTTBB.bat`. Select **Start Discord**.
4. Use the pinned dashboard in your private control channel. If it has not been created, use `/panel` once.
5. Use **Stop Discord** to shut down. Minimise the launcher to keep it running; closing requests a stop.

The launcher controls only the Discord controller. The race worker, database and crash-recovery supervisor will be implemented separately.

## Project layout

- `app/discord_bot/` - authentication, Discord commands and dashboard.
- `app/gui/` - Windows launcher and controller process management.
- `tests/` - tests that do not need Discord credentials.
- `assets/` - branding.

## Development and logging

Use the `development` branch for changes. Keep `main` for tested releases.

Run `python -m unittest discover -s tests -v` to run offline tests. The launcher saves controller output in the local ignored `logs/` folder. Private settings and runtime data stay off GitHub.
