import asyncio
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.evaluation.eval_logger import EvalLogger
from backend.harness.agent_loop import run_agent
from backend.memory.db import init_db
from backend.memory.session_store import SessionStore


class AgentLoopTests(unittest.TestCase):
    def test_agent_loop_fallback(self):
        events = []

        async def ws_send(payload):
            events.append(payload)

        async def run():
            await init_db()
            await SessionStore.ensure("s-agent-1", "u-agent-1")
            logger = EvalLogger()
            await run_agent("s-agent-1", "u-agent-1", "请帮我处理一个复杂请求", ws_send, logger)

        asyncio.run(run())
        event_types = [e["type"] for e in events]
        self.assertIn("agent_reply_chunk", event_types)
        self.assertIn("agent_reply_done", event_types)


if __name__ == "__main__":
    unittest.main()
