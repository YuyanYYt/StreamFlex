import asyncio
import threading
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app import main


class RequestCapacityTests(unittest.IsolatedAsyncioTestCase):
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
