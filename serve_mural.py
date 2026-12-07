import argparse

from intake.http_api import WallRequestHandler, create_server


class ServiceHandler(WallRequestHandler):
    def do_GET(self):
        if self.path != "/health":
            return super().do_GET()
        body = b'{"status":"ok"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description="栖桥社区艺术馆共绘墙服务")
    parser.add_argument("--host", choices=("127.0.0.1",), default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="mural.sqlite3")
    args = parser.parse_args()
    with create_server(args.db, args.port, ServiceHandler) as server:
        print(f"Listening on {args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
