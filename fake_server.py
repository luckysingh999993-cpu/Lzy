"""Local stand-in for the HTTP and WebSocket endpoints, used only by the tests."""
import base64, hashlib, socketserver, struct, sys

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline().decode()
        if not line:
            return
        method, path, _ = line.split()
        headers = {}
        while True:
            h = self.rfile.readline().decode().strip()
            if not h:
                break
            k, v = h.split(":", 1)
            headers[k.lower()] = v.strip()
        if "sec-websocket-key" in headers:
            return self.websocket(path, headers["sec-websocket-key"])
        body = self.rfile.read(int(headers.get("content-length", 0)))
        if headers.get("x-goog-api-key") != "testkey":
            return self.http(403, b'{"error":{"message":"bad key"}}')
        import json
        self.http(200, json.dumps({"echo": body.decode()}).encode())

    def http(self, code, body):
        self.wfile.write(b"HTTP/1.1 %d X\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s" % (code, len(body), body))

    def websocket(self, path, key):
        if path.startswith("/refuse"):
            return self.http(403, b"no")
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        if path.startswith("/badaccept"):
            accept = "wrong"
        self.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                          "Connection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n" % accept).encode())
        self.wfile.flush()
        if path.startswith("/badaccept"):
            return
        while True:
            opcode, data = self.read_frame()
            if opcode != 1:
                return
            if data == b"finish":
                break
            self.frame(1, data)
        self.frame(1, b"part1-", fin=False)
        self.frame(9, b"hi")
        self.frame(0, b"part2")
        self.frame(2, b'{"setupComplete":{}}')
        opcode, data = self.read_frame()
        self.frame(1, b"pong ok" if (opcode, data) == (10, b"hi") else b"pong wrong")
        self.frame(8, struct.pack(">H", 1000) + b"bye")
        self.read_frame()

    def read_frame(self):
        first, second = self.rfile.read(2)
        assert second & 0x80, "client frames must be masked"
        n = second & 0x7F
        if n == 126:
            n = struct.unpack(">H", self.rfile.read(2))[0]
        elif n == 127:
            n = struct.unpack(">Q", self.rfile.read(8))[0]
        mask = self.rfile.read(4)
        data = self.rfile.read(n)
        return first & 0x0F, bytes(b ^ mask[i % 4] for i, b in enumerate(data))

    def frame(self, opcode, data, fin=True):
        head = bytes([(0x80 if fin else 0) | opcode])
        if len(data) < 126:
            head += bytes([len(data)])
        elif len(data) < 65536:
            head += bytes([126]) + struct.pack(">H", len(data))
        else:
            head += bytes([127]) + struct.pack(">Q", len(data))
        self.wfile.write(head + data)
        self.wfile.flush()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


with Server(("127.0.0.1", 0), Handler) as server:
    print(server.server_address[1], flush=True)
    server.serve_forever()
