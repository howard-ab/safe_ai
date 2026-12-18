import unittest
import tempfile
import json
from pathlib import Path
from trace_pipeline import analyze, collect, evaluate, read_jsonl


class PipelineTests(unittest.TestCase):
    def test_demo(self):
        result = evaluate(read_jsonl(Path("demo/synthetic.jsonl")))
        self.assertEqual(result["counts"]["traces"], 3)
        self.assertEqual(result["resolved_rate_labeled"], 0.5)
        self.assertEqual(result["reasoning_coverage"], 1 / 3)
        self.assertEqual(result["error_types"], {"missing_tool_result": 1})

    def test_unknown(self):
        self.assertEqual(analyze({"messages": [], "meta_info": {}})["outcome"], "unknown")

    def test_collect_cumulative_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "session" / "completions"
            directory.mkdir(parents=True)
            user = {"role": "user", "content": "Review policy."}
            first = {"role": "assistant", "content": "Need policy."}
            second = {"role": "assistant", "content": "Review complete."}
            for i, history, response in [(1, [user], first), (2, [user, first], second)]:
                record = {"original_request": {"messages": history},
                          "response": {"choices": [{"message": response}]}}
                (directory / f"{i:04d}-demo.json").write_text(json.dumps(record))
            self.assertEqual(list(collect(root))[0]["messages"], [user, first, second])


if __name__ == "__main__":
    unittest.main()
