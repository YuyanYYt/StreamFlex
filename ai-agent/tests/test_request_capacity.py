import asyncio
import os
import threading
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app import main


class RequestCapacityTests(unittest.IsolatedAsyncioTestCase):
    def test_internal_routes_require_a_configured_matching_token(self):
        with patch.dict(os.environ, {"AGENT_INTERNAL_TOKEN": ""}):
            with self.assertRaises(HTTPException) as unavailable:
                main.verify_internal_token(None)
            self.assertEqual(unavailable.exception.status_code, 503)
        with patch.dict(os.environ, {"AGENT_INTERNAL_TOKEN": "fixture-token"}):
            self.assertIsNone(main.verify_internal_token("fixture-token"))
            with self.assertRaises(HTTPException) as unauthorized:
                main.verify_internal_token("未匹配")
            self.assertEqual(unauthorized.exception.status_code, 401)

    async def test_client_input_and_provider_failure_have_distinct_status_codes(self):
        from app.story_media import AgentInputError
        from unittest.mock import Mock

        with self.assertRaises(HTTPException) as invalid:
            await main.run_agent_call(Mock(side_effect=AgentInputError("输入无效")))
        self.assertEqual(invalid.exception.status_code, 422)
        with self.assertLogs(main.logger, "ERROR"), self.assertRaises(HTTPException) as failed:
            await main.run_agent_call(Mock(side_effect=ValueError("bad model output")))
        self.assertEqual(failed.exception.status_code, 502)

    async def test_search_remains_available_and_disconnecting_does_not_release_a_running_chat(self):
        entered = threading.Event()
        finish = threading.Event()
        chat_slots = asyncio.Semaphore(1)

        def slow_answer(_request):
            entered.set()
            finish.wait(timeout=5)
            return "done"

        with patch.object(main, "chat_slots", chat_slots), \
                patch.object(main, "request_slots", asyncio.Semaphore(2)), \
                patch.object(main, "answer_current_film", side_effect=slow_answer), \
                patch.object(main, "get_agent") as get_agent:
            get_agent.return_value.vectorize.return_value = "search-result"
            movie = asyncio.create_task(main.story_chat(None))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 2))
                self.assertEqual(await main.vectorize(None), "search-result")
                movie.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await movie
                with self.assertRaises(HTTPException) as overloaded:
                    await main.chat(None)
                self.assertEqual(overloaded.exception.status_code, 429)
                get_agent.return_value.chat.assert_not_called()
            finally:
                finish.set()
            await asyncio.wait_for(chat_slots.acquire(), timeout=2)
            chat_slots.release()
            get_agent.return_value.chat.return_value = "available"
            self.assertEqual(await main.chat(None), "available")
