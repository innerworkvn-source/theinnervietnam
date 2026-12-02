#!/usr/bin/env python3
"""Quản lý lịch cá nhân của Giám đốc qua API bằng khoá lịch (chỉ thao tác trên sự kiện lịch, không đụng dữ liệu khác).

  python3 tools/cal.py list [--from 2026-12-02] [--to 2026-12-31]
  python3 tools/cal.py add "Họp khách ABC" "2026-12-02 10:00" [--end "2026-12-02 11:00"] [--note "..."] [--remind 30]
  python3 tools/cal.py edit ID [--title ...] [--start "YYYY-MM-DD HH:MM"] [--end ...] [--note ...] [--remind N]
  python3 tools/cal.py done ID [--undo]     đánh dấu đã hoàn thành (hoặc mở lại)
  python3 tools/cal.py delete ID

Khoá lấy từ biến môi trường CALENDAR_API_KEY hoặc file .calendar-key cạnh thư mục tools (không đưa lên git).
Địa chỉ app: biến APP_URL (mặc định http://127.0.0.1:8000). Giờ theo giờ Việt Nam.
"""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
p = sub.add_parser("list"); p.add_argument("--from", dest="frm", default=""); p.add_argument("--to", default="")
p = sub.add_parser("add"); p.add_argument("title"); p.add_argument("start"); p.add_argument("--end", default="")
p.add_argument("--note", default=""); p.add_argument("--remind", type=int, default=30)
p = sub.add_parser("edit"); p.add_argument("id", type=int); p.add_argument("--title"); p.add_argument("--start"); p.add_argument("--end")
p.add_argument("--note"); p.add_argument("--remind", type=int)
p = sub.add_parser("done"); p.add_argument("id", type=int); p.add_argument("--undo", action="store_true")
p = sub.add_parser("delete"); p.add_argument("id", type=int)
a = ap.parse_args()

key = os.environ.get("CALENDAR_API_KEY", "").strip()
kf = Path(__file__).resolve().parent.parent / ".calendar-key"
if not key and kf.exists():
    key = kf.read_text().strip()
if not key:
    sys.exit("Chưa có khoá: đặt CALENDAR_API_KEY hoặc tạo file .calendar-key")
base = os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/ext/events"
T = lambda s: s.replace(" ", "T")


def call(method, url, body=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        return json.load(urllib.request.urlopen(req, timeout=15))
    except urllib.error.HTTPError as e:
        try: msg = json.load(e).get("error", "")
        except Exception: msg = ""
        sys.exit(f"Lỗi {e.code}: {msg}")
    except OSError as e:
        sys.exit(f"Không kết nối được app: {e}")


if a.cmd == "list":
    q = urllib.parse.urlencode({k: v for k, v in (("from", a.frm), ("to", a.to)) if v})
    rows = call("GET", base + ("?" + q if q else ""))
    for r in rows:
        print(("✓ " if r.get("done") else "") + f"#{r['id']} {r['start_at']}" + (f" → {r['end_at']}" if r["end_at"] else "") + f" {r['title']} (nhắc trước {r['remind_min']} phút)")
    if not rows:
        print("Không có sự kiện.")
elif a.cmd == "add":
    r = call("POST", base, {"title": a.title, "start_at": T(a.start), "end_at": T(a.end), "note": a.note, "remind_min": a.remind})
    print(f"Đã thêm: #{r['id']} {r['start_at']} {r['title']} (nhắc trước {r['remind_min']} phút)")
elif a.cmd == "edit":
    body = {k: v for k, v in (("title", a.title), ("start_at", T(a.start) if a.start else None), ("end_at", T(a.end) if a.end is not None else None),
                              ("note", a.note), ("remind_min", a.remind)) if v is not None}
    r = call("PATCH", f"{base}/{a.id}", body)
    print(f"Đã sửa: #{r['id']} {r['start_at']} {r['title']} (nhắc trước {r['remind_min']} phút)")
elif a.cmd == "done":
    r = call("PATCH", f"{base}/{a.id}", {"done": 0 if a.undo else 1})
    print(("Đã mở lại: #" if a.undo else "Đã hoàn thành: #") + f"{r['id']} {r['title']}")
else:
    r = call("DELETE", f"{base}/{a.id}")
    print(f"Đã xoá: #{r['deleted']} {r['title']}")
