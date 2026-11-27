#!/usr/bin/env python3
"""Hồi quy lỗi treo: khi Telegram gọi chậm, thao tác ghi của người dùng KHÔNG được bị chặn.

Dùng bot Telegram giả (mất 4 giây để trả lời sendMessage), chạy bộ lập lịch trong luồng riêng,
rồi đo thời gian một lần ghi database. Chạy:  python3 tests/test_db_lock.py
"""
import json, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLOW = 4


class FakeTelegram(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.path.endswith("sendMessage"):
            time.sleep(SLOW)
        out = json.dumps({"ok": True, "result": {}}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)


srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeTelegram)
threading.Thread(target=srv.serve_forever, daemon=True).start()
tmp = tempfile.TemporaryDirectory()
os.environ.update(DB_PATH=tmp.name + "/lock.db", UPLOAD_DIR=tmp.name + "/up", TELEGRAM_BOT_TOKEN="T",
                  TELEGRAM_API=f"http://127.0.0.1:{srv.server_address[1]}", RETRY_SECS="0")
sys.path.insert(0, str(ROOT))
import server  # noqa: E402

server.init_db()
with server.db() as c:
    c.execute("INSERT INTO users(name,email,salt,pw,role,is_director,telegram_chat_id) VALUES('D','d@x',x'00',x'00','admin',1,'42')")
t = threading.Thread(target=server.tick, args=(server.vn_now().replace(hour=9, minute=0),))
t.start()
time.sleep(1)  # tick đang chờ Telegram trả lời
t0 = time.time()
with server.db() as c:
    c.execute("INSERT INTO clients(name,created_at,updated_at) VALUES('X',0,0)")
waited = time.time() - t0
t.join()
srv.shutdown(); tmp.cleanup()
print(f"ghi DB trong lúc Telegram chậm {SLOW}s: mất {waited:.2f}s")
assert waited < 1.0, f"thao tác ghi bị chặn {waited:.1f}s"
print("đạt")
