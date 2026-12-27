"""Local integration checks for the optional inference contract."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import threading
import unittest
from unittest.mock import patch

from model import synthesize, validate


class ModelContract(unittest.TestCase):
    source = {"id": "S1", "text": "The observed throughput was 53 items."}
    claim = {"id": "S1", "quote": source["text"], "sentence": "Throughput was 53 items."}

    def test_rejects_bad_provenance(self):
        for mutation in [{"id": "S2"}, {"quote": "unsupported quotation"},
                         {"sentence": "Throughput was 54 items."}, {"sentence": "OK [S2]"}]:
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate({"claims": [self.claim | mutation]}, [self.source])

    def test_abstention_skips_model(self):
        with patch("model.complete") as chat:
            synthesize("why", {"status": "abstained"}, "test")
            chat.assert_not_called()

    def test_failure_preserves_answer(self):
        with patch("model.complete", return_value={"claims": []}):
            result = synthesize("why", {"status": "answered", "answer": "baseline",
                                        "evidence": [self.source]}, "test")
            self.assertEqual(result["generation"], "offline fallback")
            self.assertEqual(result["answer"], "baseline")

    def test_model_must_cover_the_primary_source(self):
        with patch("model.complete", return_value={"other": "Unrelated text."}):
            result = synthesize("why", {"status": "answered", "answer": "draft",
                                        "evidence": [self.source]}, "fixture")
            self.assertEqual(result["generation"], "offline fallback")
            self.assertNotIn("model_summary", result)

    def test_real_http_transport_with_fixture(self):
        contract = self
        captured = {}

        class Fixture(BaseHTTPRequestHandler):
            def do_POST(self):
                captured["url"] = self.path
                captured["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                content = json.dumps({"S1": contract.claim["sentence"]})
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Fixture) as server:
            server.timeout = 4
            worker = threading.Thread(target=server.handle_request, daemon=True)
            worker.start()
            with patch.dict(os.environ, RAG_URL=f"http://127.0.0.1:{server.server_port}/v1"):
                result = synthesize("why", {"status": "answered", "answer": "draft",
                                            "evidence": [self.source]}, "fixture")
            worker.join(timeout=5)
        self.assertEqual(captured["url"], "/v1/chat/completions")
        self.assertEqual(captured["body"]["model"], "fixture")
        self.assertEqual(captured["body"]["response_format"]["type"], "json_schema")
        self.assertEqual(result["model_summary"], "Throughput was 53 items. [S1]")
