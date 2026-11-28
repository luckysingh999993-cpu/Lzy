#!/usr/bin/env python3
"""
Small relay for LZY auto replies. The Google API key stays on this server.

The app sends its own access token in the "x-goog-api-key" header; this server checks it,
applies limits and forwards only text reply requests to Gemini. Message content is never logged.

It speaks plain HTTP and listens on 127.0.0.1. Put it behind an HTTPS reverse proxy.
Standard library only. Settings (environment variables):
  GEMINI_API_KEY   required
  LZY_TOKENS       required, "name:token,name2:token2" (each token at least 20 characters)
  ALLOWED_MODELS   default "gemini-3.5-flash-lite"
  PER_MINUTE       requests per token per minute, default 20
  PER_DAY          requests per token per day, default 500
  HOST, PORT       default 127.0.0.1 and 8080
"""
import hmac
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GOOGLE = "https://generativelanguage.googleapis.com"
MAX_BODY = 100_000
MAX_TOKENS = 2048
PATH = re.compile(r"/v1beta/models/([A-Za-z0-9._-]{1,80})(:generateContent)?")


class Config:
    def __init__(self, env):
        self.key = env.get("GEMINI_API_KEY", "").strip()
        if not self.key:
            raise ValueError("GEMINI_API_KEY is not set")
        self.tokens = {}
        for item in env.get("LZY_TOKENS", "").split(","):
            if not item.strip():
                continue
            name, _, token = item.strip().partition(":")
            if not name or len(token) < 20 or not token.isascii():
                raise ValueError("each LZY_TOKENS entry must be name:token with a token of 20+ characters")
            self.tokens[name] = token
        if not self.tokens:
            raise ValueError("LZY_TOKENS is not set")
        self.models = {m.strip() for m in env.get("ALLOWED_MODELS", "gemini-3.5-flash-lite").split(",") if m.strip()}
        self.per_minute = int(env.get("PER_MINUTE", "20"))
        self.per_day = int(env.get("PER_DAY", "500"))
        self.upstream = GOOGLE


class Limiter:
    """Counts in memory: a restart resets them."""

    def __init__(self, per_minute, per_day, clock=time.time):
        self.per_minute, self.per_day, self.clock = per_minute, per_day, clock
        self.recent, self.days = {}, {}
        self.lock = threading.Lock()

    def allow(self, name):
        with self.lock:
            now = self.clock()
            recent = [t for t in self.recent.get(name, []) if now - t < 60]
            day = int(now // 86400)
            last_day, used = self.days.get(name, (day, 0))
            if last_day != day:
                used = 0
            ok = len(recent) < self.per_minute and used < self.per_day
            if ok:
                recent.append(now)
                used += 1
            self.recent[name], self.days[name] = recent, (day, used)
            return ok


def clean_request(raw):
    """Keeps only what a text reply needs, so a leaked token cannot use other (costly) features."""
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) - {"systemInstruction", "contents", "generationConfig"}:
        raise ValueError("unsupported field")

    def text_only(content):
        if not isinstance(content, dict) or set(content) - {"role", "parts"}:
            raise ValueError("bad content")
        parts = content.get("parts")
        if not isinstance(parts, list) or not parts:
            raise ValueError("bad parts")
        for part in parts:
            if not isinstance(part, dict) or set(part) != {"text"} or not isinstance(part["text"], str):
                raise ValueError("only text is allowed")

    contents = data.get("contents")
    if not isinstance(contents, list) or not 1 <= len(contents) <= 60:
        raise ValueError("bad contents")
    for content in contents:
        text_only(content)
    if "systemInstruction" in data:
        text_only(data["systemInstruction"])
    data["generationConfig"] = {"responseMimeType": "application/json", "maxOutputTokens": MAX_TOKENS}
    return json.dumps(data).encode()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def make_server(config, host, port):
    limiter = Limiter(config.per_minute, config.per_day)
    opener = urllib.request.build_opener(NoRedirect)

    class Handler(BaseHTTPRequestHandler):
        timeout = 30
        server_version = "lzy-relay"
        sys_version = ""

        def log_message(self, fmt, *args):
            pass

        def reply(self, code, body):
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            print(f"{time.strftime('%F %T')} {getattr(self, 'who', '-')} {self.command} {code}", flush=True)

        def fail(self, code, message):
            self.reply(code, json.dumps({"error": {"message": message}}).encode())

        def authorised(self):
            given = self.headers.get("x-goog-api-key", "").encode("utf-8", "replace")
            for name, token in config.tokens.items():
                if hmac.compare_digest(given, token.encode()):
                    self.who = name
                    return True
            self.fail(401, "unknown access token")
            return False

        def handle_api(self, post):
            if not self.authorised():
                return
            match = PATH.fullmatch(self.path)
            if not match or bool(match.group(2)) != post:
                return self.fail(404, "not found")
            if match.group(1) not in config.models:
                return self.fail(403, "this model is not allowed on the server")
            body = None
            if post:
                try:
                    length = int(self.headers.get("Content-Length", ""))
                except ValueError:
                    return self.fail(411, "length required")
                if not 0 < length <= MAX_BODY:
                    return self.fail(413, "request too large")
                try:
                    body = clean_request(self.rfile.read(length))
                except (ValueError, RecursionError):
                    return self.fail(400, "invalid request")
            if not limiter.allow(self.who):
                return self.fail(429, "server limit reached")
            self.forward(body)

        def forward(self, body):
            request = urllib.request.Request(config.upstream + self.path, data=body, headers={
                "x-goog-api-key": config.key, "Content-Type": "application/json"})
            try:
                with opener.open(request, timeout=40) as response:
                    self.reply(response.status, response.read())
            except urllib.error.HTTPError as e:
                try:
                    message = str(json.loads(e.read())["error"]["message"])[:300]
                except (ValueError, KeyError, TypeError, OSError):
                    message = "upstream error"
                # A rejected Google key is a server problem, not a bad app token.
                code = 502 if e.code in (301, 302, 303, 307, 308, 401, 403) else e.code
                self.fail(code, message.replace(config.key, "***"))
            except (urllib.error.URLError, OSError):
                self.fail(503, "could not reach Gemini")

        def do_GET(self):
            self.handle_api(False)

        def do_POST(self):
            self.handle_api(True)

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    try:
        settings = Config(os.environ)
    except ValueError as error:
        sys.exit(f"Configuration error: {error}")
    server = make_server(settings, os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8080")))
    print("LZY relay listening on %s:%d (put HTTPS in front of it)" % server.server_address[:2], flush=True)
    server.serve_forever()
