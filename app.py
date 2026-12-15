"""app.py - веб-пульт заказов фрилансера: одна страница поверх SQLite, без внешних зависимостей.

    python3 app.py                  # http://127.0.0.1:8787
    python3 app.py --port 9000
    python3 app.py --snapshot out.html   # статичная страница с данными внутри (для скриншота)

API:
    GET  /api/state?platform=&status=   заказы, сводка по деньгам, список площадок
    POST /api/orders/<id>/status        {"status": "work"} - перевести заказ на другой этап
    GET  /health                        ok
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import db

PAGE = (db.ROOT / "static" / "index.html").read_text(encoding="utf-8")
STATUS_URL = re.compile(r"^/api/orders/(\d+)/status$")


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


def state(platform: str = "", status: str = "") -> dict:
    con = db.connect()
    try:
        t = now()
        return {
            "now": t.isoformat(),
            "statuses": [{"key": k, "label": v} for k, v in db.STATUSES],
            "platforms": db.platforms(con),
            "summary": db.summary(con, t, platform),
            "orders": db.list_orders(con, t, platform, status),
        }
    finally:
        con.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "OrdersHub/1.0"

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/":
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif u.path == "/api/state":
            self._json(200, state(q.get("platform", ""), q.get("status", "")))
        elif u.path == "/health":
            self._send(200, b"ok", "text/plain; charset=utf-8")
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        m = STATUS_URL.match(urlparse(self.path).path)
        if not m:
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            con = db.connect()
            try:
                order = db.set_status(con, int(m.group(1)), str(body.get("status", "")), now())
            finally:
                con.close()
        except (ValueError, json.JSONDecodeError) as e:
            return self._json(400, {"error": str(e)})
        if order is None:
            return self._json(404, {"error": "заказ не найден"})
        self._json(200, order)

    def log_message(self, fmt, *args) -> None:  # короткий лог в консоль
        print("%s %s" % (self.command, self.path))


def snapshot(out: Path) -> None:
    """Страница с уже встроенными данными: открывается как файл, без сервера."""
    data = json.dumps(state(status="active"), ensure_ascii=False).replace("</", "<\\/")
    html = PAGE.replace("<script>", "<script>window.SNAPSHOT=%s;\n" % data, 1)
    out.write_text(html, encoding="utf-8")
    print("Снимок страницы: %s" % out)


def main() -> None:
    ap = argparse.ArgumentParser(description="Пульт заказов фрилансера")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--snapshot", type=Path, help="сохранить статичную страницу и выйти")
    a = ap.parse_args()
    if not db.DB_PATH.exists():
        print("База пустая. Сначала запустите: python3 seed.py")
    if a.snapshot:
        return snapshot(a.snapshot)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print("Пульт: http://%s:%d  (Ctrl+C - остановить)" % (a.host, a.port))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
