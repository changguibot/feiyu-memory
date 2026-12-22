"""肥鱼梦境实验室的可选实时模式。所有请求限于本机同源页面。"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import threading
import webbrowser


ROOT = Path(__file__).resolve().parent


class LabServer(ThreadingHTTPServer):
    def __init__(self, page, data, generate):
        super().__init__(("127.0.0.1", 0), Handler)
        self.authority = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.authority
        self.page = page
        self.data = data
        self.generate = generate
        self.model_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    timeout = 10
    server: LabServer

    def log_message(self, *_):
        pass

    def reply(self, code, body):
        if isinstance(body, bytes):
            mime = "text/html"
        else:
            mime = "application/json"
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'; connect-src 'self'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get_all("Host") != [self.server.authority]:
            return self.reply(403, {"error": "请通过本机地址打开页面。"})
        if self.path != "/":
            return self.reply(404, {"error": "没有这个页面。"})
        self.reply(200, self.server.page)

    def do_POST(self):
        if (self.headers.get_all("Host") != [self.server.authority]
                or self.headers.get_all("Origin") != [self.server.origin]):
            return self.reply(403, {"error": "请通过本机页面生成梦境。"})
        if self.path != "/api/dream":
            return self.reply(404, {"error": "没有这个接口。"})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "需要 JSON 格式。"})
        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or len(lengths) != 1
                or not lengths[0].isascii() or not lengths[0].isdigit()
                or len(lengths[0]) > 2 or not 2 <= int(lengths[0]) <= 64):
            return self.reply(400, {"error": "请求长度不正确。"})
        raw = self.rfile.read(int(lengths[0]))
        try:
            if len(raw) != int(lengths[0]) or json.loads(raw.decode("utf-8")) != {}:
                raise ValueError
        except ValueError:
            return self.reply(400, {"error": "此接口只接受空对象。"})

        if not self.server.model_lock.acquire(blocking=False):
            return self.reply(503, {"error": "肥鱼正在做梦，请等这一场结束。"})
        try:
            dream = self.server.generate(self.server.data, secrets.randbelow(2**31 - 1) + 1)
        except ValueError:
            return self.reply(503, {"error": "这次没拼出完整的梦，请再试一次。"})
        except Exception:
            return self.reply(503, {"error": "请确认本机 Ollama 已启动，并已安装 deepseek-r1:1.5b。"})
        finally:
            self.server.model_lock.release()
        self.reply(200, dream)


def create_server():
    from .dream_model import make_dream

    page = (ROOT.parent / "docs" / "index.html").read_bytes().replace(
        b'<html lang="zh-CN">', b'<html lang="zh-CN" data-feiyu-live>', 1)
    data = json.loads((ROOT / "experiment.json").read_text(encoding="utf-8"))
    return LabServer(page, data, make_dream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="只启动本机服务")
    args = parser.parse_args()
    with create_server() as server:
        url = server.origin + "/"
        print(url, flush=True)
        print("使用实时做梦时请保留本窗口。按 Ctrl+C 结束服务。", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
