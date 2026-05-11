import asyncio
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.router.classifier import route


class ClassifierTests(unittest.TestCase):
    def test_rule_translate(self):
        result = asyncio.run(route("帮我翻译这句话", "s-test-1", "u-test-1"))
        self.assertEqual(result["route"], "fast_path")
        self.assertEqual(result.get("intent"), "translate")

    def test_rule_complex(self):
        result = asyncio.run(route("先翻译，然后再总结一下", "s-test-2", "u-test-2"))
        self.assertEqual(result["route"], "agent_loop")


if __name__ == "__main__":
    unittest.main()
