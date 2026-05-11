import asyncio
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.memory.db import init_db
from backend.memory.session_store import SessionStore
from backend.router.fast_path import fast_translate


class FastPathTests(unittest.TestCase):
    def test_fast_translate(self):
        events = []

        async def ws_send(payload):
            events.append(payload)

        async def run():
            await init_db()
            await SessionStore.ensure("s-fast-1", "u-fast-1")
            await fast_translate("hello", "s-fast-1", "u-fast-1", ws_send)

        asyncio.run(run())
        event_types = [e["type"] for e in events]
        self.assertIn("agent_reply_chunk", event_types)
        self.assertIn("agent_reply_done", event_types)


if __name__ == "__main__":
    unittest.main()
