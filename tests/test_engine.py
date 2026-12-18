"""Tes mesin dengan mock provider OpenAI-compatible lokal."""

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from orca_agent.engine import Engine


class MockProvider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = json.dumps({"data": [{"id": "mock-model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        messages = payload.get("messages", [])
        has_tool_result = any(m.get("role") == "tool" for m in messages)
        if payload.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            if has_tool_result:
                chunks = [{"choices": [{"delta": {"content": "File sudah dibuat."}}]},
                          {"choices": [], "usage": {"prompt_tokens": 10,
                                                     "completion_tokens": 5}}]
            else:
                chunks = [{"choices": [{"delta": {"tool_calls": [{
                    "index": 0, "id": "call_1", "type": "function",
                    "function": {"name": "write_file", "arguments":
                                 json.dumps({"path": "contoh.txt",
                                             "content": "halo orca\n"})}}]}}]}]
            for chunk in chunks:
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
        else:
            body = json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)


class TestEngine(unittest.TestCase):
    def test_tool_loop_with_permission(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), MockProvider)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        with tempfile.TemporaryDirectory() as d, \
                tempfile.TemporaryDirectory() as data:
            os.environ["ORCA_DATA_DIR"] = data
            cfg = {"api_key": "test", "model": "mock-model",
                   "base_url": f"http://127.0.0.1:{port}/v1"}
            engine = Engine(cfg, Path(d))
            asked = []
            result = engine.send(
                "buatkan file contoh",
                ask_permission=lambda label, diff: asked.append(label) or True)
            self.assertEqual(result, "File sudah dibuat.")
            self.assertEqual((Path(d) / "contoh.txt").read_text(), "halo orca\n")
            self.assertTrue(asked)
            self.assertGreater(engine.tokens_in, 0)
        server.shutdown()


if __name__ == "__main__":
    unittest.main()
