import importlib.util
import json
import os
import tempfile
import unittest


ROOT = os.path.dirname(os.path.dirname(__file__))
SPEC = importlib.util.spec_from_file_location("memory_distill", os.path.join(ROOT, "distill.py"))
distill = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(distill)


class CodexAdapterTest(unittest.TestCase):
    def test_parse_codex_session(self):
        rows = [
            {
                "timestamp": "2026-07-31T00:00:00Z",
                "type": "session_meta",
                "payload": {"id": "session-1", "cwd": "/tmp/demo"},
            },
            {
                "timestamp": "2026-07-31T00:00:01Z",
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": "<environment_context>noise</environment_context>"}],
                },
            },
            {
                "timestamp": "2026-07-31T00:00:02Z",
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": "记住这个项目决策"}],
                },
            },
            {
                "timestamp": "2026-07-31T00:00:03Z",
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "已经记录"}],
                },
            },
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", encoding="utf-8", delete=False) as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            path = f.name
        try:
            parsed = distill.parse_transcript(path)
        finally:
            os.unlink(path)
        self.assertEqual(parsed["session_id"], "session-1")
        self.assertEqual(parsed["cwd"], "/tmp/demo")
        self.assertEqual(parsed["messages"], [
            ("user", "记住这个项目决策"),
            ("assistant", "已经记录"),
        ])

    def test_codex_sessions_are_recursive(self):
        with tempfile.TemporaryDirectory() as root:
            nested = os.path.join(root, "2026", "07", "31")
            os.makedirs(nested)
            path = os.path.join(nested, "rollout.jsonl")
            open(path, "w", encoding="utf-8").close()
            old_provider, old_root = distill.PROVIDER, distill.PROJECTS_ROOT
            try:
                distill.PROVIDER = "codex"
                distill.PROJECTS_ROOT = root
                self.assertEqual(distill._session_candidates(), [path])
            finally:
                distill.PROVIDER, distill.PROJECTS_ROOT = old_provider, old_root

    def test_weekly_schema_is_separate(self):
        schema = distill._codex_schema("weekly")
        self.assertEqual(
            set(schema["required"]),
            {"highlights", "progress", "resume_worthy", "next"},
        )
        self.assertNotIn("summary", schema["properties"])


if __name__ == "__main__":
    unittest.main()
