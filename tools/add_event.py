#!/usr/bin/env python3
"""Thêm sự kiện vào lịch cá nhân của Giám đốc qua API (khoá chỉ có quyền thêm lịch).

Dùng:  python3 tools/add_event.py "Họp khách ABC" "2026-12-02 10:00" [--end "2026-12-02 11:00"] [--note "..."] [--remind 30]
Khoá lấy từ biến môi trường CALENDAR_API_KEY hoặc file .calendar-key cạnh thư mục tools (không đưa lên git).
Địa chỉ app: biến APP_URL (mặc định http://127.0.0.1:8000).
"""
import argparse, json, os, sys, urllib.error, urllib.request
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("title"); ap.add_argument("start", help="YYYY-MM-DD HH:MM (giờ Việt Nam)")
ap.add_argument("--end", default=""); ap.add_argument("--note", default=""); ap.add_argument("--remind", type=int, default=30, help="số phút nhắc trước (0 = không nhắc)")
a = ap.parse_args()

key = os.environ.get("CALENDAR_API_KEY", "").strip()
kf = Path(__file__).resolve().parent.parent / ".calendar-key"
if not key and kf.exists():
    key = kf.read_text().strip()
if not key:
    sys.exit("Chưa có khoá: đặt CALENDAR_API_KEY hoặc tạo file .calendar-key")
body = {"title": a.title, "start_at": a.start.replace(" ", "T"), "end_at": a.end.replace(" ", "T"), "note": a.note, "remind_min": a.remind}
req = urllib.request.Request(os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/ext/events",
                             data=json.dumps(body).encode(), method="POST",
                             headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
try:
    r = json.load(urllib.request.urlopen(req, timeout=15))
    print(f"Đã thêm: #{r['id']} {r['start_at']} {r['title']} (nhắc trước {r['remind_min']} phút)")
except urllib.error.HTTPError as e:
    try: msg = json.load(e).get("error", "")
    except Exception: msg = ""
    sys.exit(f"Lỗi {e.code}: {msg}")
except OSError as e:
    sys.exit(f"Không kết nối được app: {e}")
