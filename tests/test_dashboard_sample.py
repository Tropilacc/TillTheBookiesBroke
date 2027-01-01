from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from app.discord_bot.dashboard_settings import DashboardSettings
from app.discord_bot.dashboard_view import DashboardView
from app.racing.sample_session import SampleSession


class DashboardSampleTests(IsolatedAsyncioTestCase):
    async def test_panel_gates_start_and_recovers_online(self):
        settings = DashboardSettings(bookmaker="TAB", message_id=7)
        session = SampleSession(Mock())
        view = DashboardView(settings, 1, 2, 3, session, AsyncMock())
        self.assertTrue(view.is_persistent())
        view.make_embed()
        self.assertFalse(view.start_button.disabled)
        for mode in ("COLLECTION", "LIVE"):
            settings.mode = mode
            view.make_embed()
            self.assertTrue(view.start_button.disabled)
        settings.mode = "TEST"
        settings.test_source = "REAL"
        view.make_embed()
        self.assertTrue(view.start_button.disabled)
        settings.test_source = "SAMPLE"
        session.status = "RUNNING"
        view.make_embed()
        self.assertTrue(view.bookmaker_select.disabled)
        self.assertTrue(view.start_button.disabled)
        session.status = "IDLE"
        view.make_embed(online=False)
        self.assertTrue(all(item.disabled for item in view.children))
        view.make_embed(online=True)
        self.assertFalse(view.start_button.disabled)

    async def test_owner_guild_channel_and_pinned_message_are_required(self):
        settings = DashboardSettings(bookmaker="TAB", message_id=7)
        view = DashboardView(settings, 1, 2, 3, SampleSession(), AsyncMock())
        event = SimpleNamespace(guild_id=1, channel_id=2,
                                user=SimpleNamespace(id=3),
                                message=SimpleNamespace(id=7),
                                response=AsyncMock())
        self.assertTrue(await view.interaction_check(event))
        event.user.id = 4
        self.assertFalse(await view.interaction_check(event))
        event.user.id = 3
        event.message.id = 8
        self.assertFalse(await view.interaction_check(event))
        event.message.id = 7
        event.channel_id = 5
        self.assertFalse(await view.interaction_check(event))

    async def test_start_callback_launches_fictional_session(self):
        from uuid import uuid4
        from app.racing.sample_session import SampleResult
        settings = DashboardSettings(bookmaker="Ladbrokes", message_id=7)
        result = SampleResult(uuid4(), {"Price observations": 48, "Result snapshots": 6}, True)
        runner = Mock(return_value=result)
        session = SampleSession(runner)
        refresh = AsyncMock()
        view = DashboardView(settings, 1, 2, 3, session, refresh)
        interaction = SimpleNamespace(response=AsyncMock(), followup=AsyncMock())
        await view.start_button.callback(interaction)
        await session.wait()
        runner.assert_called_once_with("LADBROKES")
        self.assertEqual(session.status, "COMPLETED")
        self.assertIn("48 prices", str(view.make_embed().to_dict()))
        self.assertGreaterEqual(refresh.await_count, 2)
