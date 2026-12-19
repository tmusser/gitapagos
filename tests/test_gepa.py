"""Test the real optional optimizer without credentials or paid requests."""

import importlib.util
import json
import os
import runpy
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from gitapagos import Case, Experiment, evolve


@unittest.skipUnless(importlib.util.find_spec("gepa"), "install the gepa extra")
class Reflection(unittest.TestCase):
    def test_optimizer_sees_only_training_and_respects_limit(self):
        prompts = []

        def reflect(prompt):
            prompts.append(str(prompt))
            return "```\nnew\n```"

        exp = Experiment(
            name="Reflection",
            objective="Evolve a skill",
            files=("skill.md",),
            model="unchanged",
            reflect=reflect,
            train=[Case("train", "training-only", "new")],
            holdout=[Case("holdout", "holdout-only", "new")],
            predict=lambda f, x, m: f["skill.md"].strip(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "skill.md"
            path.write_text("old")
            r = evolve(exp, Path(tmp), gepa=True, budget=1)
            self.assertEqual(path.read_text(), "old")
        self.assertTrue(r["ready"])
        self.assertEqual(len(prompts), 1)
        self.assertIn("training-only", prompts[0])
        self.assertNotIn("holdout-only", prompts[0])
        self.assertEqual(r["trials"][1]["parent"], 0)

    def test_verifier_over_local_chat_protocol(self):
        requests = []

        class Stub(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, data))
                messages = data["messages"]
                if len(messages) == 1:
                    answer = "```\nUpdated verifier\n```"
                elif messages[0]["content"].startswith("Updated verifier"):
                    answer = "REVIEW_REQUIRED"
                else:
                    answer = "UNKNOWN"
                body = json.dumps(
                    {"choices": [{"message": {"content": answer}}]}
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        root = Path(__file__).resolve().parents[1] / "examples" / "verify"
        with HTTPServer(("127.0.0.1", 0), Stub) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with patch.dict(
                    os.environ,
                    {
                        "GITAPAGOS_MODEL": "pinned",
                        "GITAPAGOS_API_KEY": "",
                        "NO_PROXY": "127.0.0.1",
                        "no_proxy": "127.0.0.1",
                        "GITAPAGOS_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
                    },
                ):
                    exp = runpy.run_path(str(root / "experiment.py"))["experiment"]
                    result = evolve(exp, root, gepa=True, budget=1)
            finally:
                server.shutdown()
        self.assertEqual(len(requests), 2 * len(exp.train) + 1 + 2 * len(exp.holdout))
        self.assertTrue(
            all(
                path == "/v1/chat/completions" and payload["model"] == "pinned"
                for path, payload in requests
            )
        )
        self.assertEqual(result["winner"], 1)
        self.assertTrue(result["ready"])
