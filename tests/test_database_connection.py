import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import psycopg

from app.database import check, connection


class DatabaseConnectionTests(unittest.TestCase):
    def setUp(self):
        self.settings = connection.DatabaseSettings(
            host="127.0.0.1",
            port=5432,
            name="test_db",
            user="test_user",
            password="test-${literal}-password",
        )

    def test_load_settings_preserves_literal_password(self):
        with tempfile.TemporaryDirectory() as folder:
            env_file = Path(folder) / ".env"
            env_file.write_text(
                "DB_HOST=127.0.0.1\nDB_PORT=5432\n"
                "DB_NAME=test_db\nDB_USER=test_user\n"
                "DB_PASSWORD='test-${literal}-password'\n",
                encoding="utf-8-sig",
            )
            settings = connection.load_settings(env_file)
            self.assertEqual(settings, self.settings)
            self.assertNotIn(settings.password, repr(settings))

    def test_missing_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text("DB_HOST=127.0.0.1\n", encoding="utf-8")
            with self.assertRaisesRegex(
                connection.DatabaseSettingsError, "DB_PASSWORD"
            ):
                connection.load_settings(path)

    def test_invalid_port(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text(
                "DB_HOST=localhost\nDB_PORT=99999\nDB_NAME=test\n"
                "DB_USER=test\nDB_PASSWORD=placeholder\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                connection.DatabaseSettingsError, "DB_PORT"
            ):
                connection.load_settings(path)

    @patch("app.database.connection.psycopg.connect")
    def test_connect_passes_parameters_separately(self, driver):
        connection.connect(self.settings)
        driver.assert_called_once_with(
            host="127.0.0.1",
            port=5432,
            dbname="test_db",
            user="test_user",
            password=self.settings.password,
            connect_timeout=5,
            application_name="ttbb",
        )

    @patch("app.database.check.connect")
    @patch("app.database.check.load_settings")
    def test_check_success(self, load, connect):
        load.return_value = self.settings
        cursor = connect.return_value.__enter__.return_value.cursor
        cursor.return_value.__enter__.return_value.fetchone.return_value = (
            "test_db", "test_user", 1
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(check.main(), 0)
        self.assertIn("Read-only query: OK", output.getvalue())
        self.assertNotIn(self.settings.password, output.getvalue())

    @patch("app.database.check.connect")
    @patch("app.database.check.load_settings")
    def test_failed_check_keeps_password_private(self, load, connect):
        load.return_value = self.settings
        connect.side_effect = psycopg.OperationalError(
            self.settings.password
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(check.main(), 1)
        self.assertNotIn(self.settings.password, output.getvalue())


if __name__ == "__main__":
    unittest.main()
