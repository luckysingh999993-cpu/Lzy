"""Tests the relay against a local stand-in for Gemini. Run: python3 backend/test_server.py"""
import contextlib
import io
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402

TOKEN = "t" * 32
KEY = "google-secret-key"
MODEL = "/v1beta/models/gemini-3.5-flash-lite"
GOOD = {"systemInstruction": {"parts": [{"text": "s"}]},
        "contents": [{"role": "user", "parts": [{"text": "नमस्ते"}]}],
        "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 999999}}


class Upstream(BaseHTTPRequestHandler):
    seen = []
    status = 200

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.answer(None)

    def do_POST(self):
        self.answer(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    def answer(self, body):
        Upstream.seen.append((self.path, self.headers.get("x-goog-api-key"), body))
        out = json.dumps({"ok": True} if Upstream.status == 200 else {"error": {"message": "bad " + KEY}}).encode()
        self.send_response(Upstream.status)
        if Upstream.status == 302:
            self.send_header("Location", "http://127.0.0.1:1/")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def start(s):
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % s.server_address[1]


class RelayTest(unittest.TestCase):
    def setUp(self):
        Upstream.seen, Upstream.status = [], 200
        self.upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        config = server.Config({"GEMINI_API_KEY": KEY, "LZY_TOKENS": "phone:" + TOKEN, "PER_MINUTE": "3"})
        config.upstream = start(self.upstream)
        self.relay = server.make_server(config, "127.0.0.1", 0)
        self.base = start(self.relay)
        self.log = io.StringIO()
        self.capture = contextlib.redirect_stdout(self.log)
        self.capture.__enter__()

    def tearDown(self):
        self.capture.__exit__(None, None, None)
        for s in (self.relay, self.upstream):
            s.shutdown()
            s.server_close()

    def call(self, path=MODEL + ":generateContent", body=GOOD, token=TOKEN):
        data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data=data, headers={"x-goog-api-key": token})
        try:
            with urllib.request.urlopen(request, timeout=10) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_forwards_with_google_key_and_caps_output(self):
        self.assertEqual(self.call()[0], 200)
        path, key, body = Upstream.seen[0]
        self.assertEqual((path, key), (MODEL + ":generateContent", KEY))
        self.assertEqual(body["generationConfig"]["maxOutputTokens"], 2048)
        self.assertEqual(body["contents"][0]["parts"][0]["text"], "नमस्ते")

    def test_model_check(self):
        self.assertEqual(self.call(MODEL, None)[0], 200)

    def test_wrong_token(self):
        for token in ("", "x" * 32, KEY):
            self.assertEqual(self.call(token=token)[0], 401)
        self.assertEqual(Upstream.seen, [])

    def test_refuses_other_paths_models_and_features(self):
        self.assertEqual(self.call("/v1beta/files")[0], 404)
        self.assertEqual(self.call(MODEL + ":generateContent?key=a")[0], 404)
        self.assertEqual(self.call("/v1beta/models/expensive:generateContent")[0], 403)
        for bad in (dict(GOOD, tools=[{"googleSearch": {}}]), {"contents": []}, b"nope", b"[" * 50000,
                    {"contents": [{"parts": [{"inlineData": {"data": "AA"}}]}]}):
            self.assertEqual(self.call(body=bad)[0], 400)
        self.assertEqual(Upstream.seen, [])

    def test_large_body(self):
        try:
            status = self.call(body=b"x" * 100001)[0]
        except (urllib.error.URLError, ConnectionError):
            status = 413  # the server may close before the upload finishes
        self.assertEqual(status, 413)
        self.assertEqual(Upstream.seen, [])

    def test_rate_limit(self):
        self.assertEqual([self.call()[0] for _ in range(5)], [200, 200, 200, 429, 429])

    def test_upstream_errors_hide_key(self):
        for upstream, expected in ((429, 429), (500, 500), (403, 502), (302, 502)):
            Upstream.status = upstream
            self.relay.shutdown()
            self.relay.server_close()
            config = server.Config({"GEMINI_API_KEY": KEY, "LZY_TOKENS": "phone:" + TOKEN})
            config.upstream = "http://127.0.0.1:%d" % self.upstream.server_address[1]
            self.relay = server.make_server(config, "127.0.0.1", 0)
            self.base = start(self.relay)
            status, text = self.call()
            self.assertEqual(status, expected)
            self.assertNotIn(KEY, text)

    def test_log_has_no_secrets_or_messages(self):
        self.call()
        self.call(token="y" * 32)
        # The log line is printed just after the answer is sent.
        for _ in range(100):
            if self.log.getvalue().count("\n") >= 2:
                break
            threading.Event().wait(0.02)
        log = self.log.getvalue()
        self.assertIn("phone POST 200", log)
        for secret in (KEY, TOKEN, "नमस्ते", "y" * 32):
            self.assertNotIn(secret, log)

    def test_daily_limit_resets(self):
        now = [0.0]
        limiter = server.Limiter(100, 2, lambda: now[0])
        self.assertEqual([limiter.allow("a") for _ in range(3)], [True, True, False])
        now[0] = 86401
        self.assertTrue(limiter.allow("a"))

    def test_config_is_required(self):
        for env in ({}, {"GEMINI_API_KEY": KEY}, {"GEMINI_API_KEY": KEY, "LZY_TOKENS": "a:short"}):
            with self.assertRaises(ValueError):
                server.Config(env)


if __name__ == "__main__":
    unittest.main()
