from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from app.racing.sample_session import SampleResult, SampleSession


def settings(mode="TEST", source="SAMPLE", bookmaker="TAB"):
    return SimpleNamespace(mode=mode, test_source=source, bookmaker=bookmaker)


class SampleSessionTests(IsolatedAsyncioTestCase):
    async def test_only_test_sample_can_start(self):
        runner = Mock()
        session = SampleSession(runner)
        for draft in (settings("LIVE"), settings("COLLECTION"),
                      settings(source="REAL"), settings(bookmaker=None),
                      settings(bookmaker="UNKNOWN")):
            self.assertFalse(session.start(draft, AsyncMock()))
        runner.assert_not_called()

    async def test_sample_finishes_and_duplicate_start_is_rejected(self):
        result = SampleResult(uuid4(), {"Price observations": 48}, True)
        runner = Mock(return_value=result)
        refresh = AsyncMock()
        session = SampleSession(runner)
        draft = settings(bookmaker="Sportsbet")
        self.assertTrue(session.start(draft, refresh))
        self.assertFalse(session.can_start(draft))
        self.assertFalse(session.start(draft, refresh))
        draft.bookmaker = "TAB"
        await session.wait()
        runner.assert_called_once_with("SPORTSBET")
        self.assertEqual(session.status, "COMPLETED")
        self.assertEqual(session.result, result)
        refresh.assert_awaited_once()
        self.assertTrue(session.can_start(draft))

    async def test_failure_is_not_reported_as_success(self):
        session = SampleSession(Mock(side_effect=RuntimeError("private")))
        refresh = AsyncMock()
        self.assertTrue(session.start(settings(), refresh))
        await session.wait()
        self.assertEqual(session.status, "FAILED")
        self.assertIsNone(session.result)
        refresh.assert_awaited_once()
