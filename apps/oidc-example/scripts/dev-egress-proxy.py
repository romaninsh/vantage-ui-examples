"""Dev only (compose.dev.yaml, dir-egress): an HTTP CONNECT proxy inside dir's network
namespace, so dir running on the host reaches what the dir container reaches (kube-mock, the
idp back channel, gha-mock) by their names, with TLS end to end. Plain http requests are
forwarded too."""

import select
import socket
import socketserver
import sys
from http.server import BaseHTTPRequestHandler


class Proxy(BaseHTTPRequestHandler):
    def do_CONNECT(self):
        host, port = self.path.rsplit(":", 1)
        try:
            # Short: a stopped service must fail fast, as it does in the cluster (test_90).
            upstream = socket.create_connection((host, int(port)), timeout=1)
        except OSError as e:
            self.send_error(502, str(e))
            return
        self.send_response(200, "Connection established")
        self.end_headers()
        pipe(self.connection, upstream)

    def forward(self):
        # An absolute-form http:// request: replay it to its host.
        target = self.path.split("://", 1)[1]
        hostport, _, path = target.partition("/")
        host, _, port = hostport.partition(":")
        upstream = socket.create_connection((host, int(port or 80)), timeout=5)
        lines = [f"{self.command} /{path} {self.request_version}"]
        lines += [f"{k}: {v}" for k, v in self.headers.items() if k.lower() != "proxy-connection"]
        upstream.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        length = int(self.headers.get("content-length") or 0)
        if length:
            upstream.sendall(self.rfile.read(length))
        pipe(self.connection, upstream)

    do_GET = do_POST = do_PUT = do_DELETE = forward

    def log_message(self, *args):
        pass


def pipe(a, b):
    socks = [a, b]
    while True:
        ready, _, _ = select.select(socks, [], [], 30)
        if not ready:
            return
        for s in ready:
            data = s.recv(65536)
            if not data:
                return
            (b if s is a else a).sendall(data)


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    # Bound to the dev network's address only (argv[2], a name), so nothing on the service's
    # other networks reaches the proxy (test_80).
    Server((socket.gethostbyname(sys.argv[2]), int(sys.argv[1])), Proxy).serve_forever()
