#!/usr/bin/env python3
"""Sửa hạn / trạng thái / link của một task. Mặc định CHỈ XEM TRƯỚC; thêm --confirm mới ghi.

  python3 tools/edit_task.py "Merry Christmas" --due 2026-12-23
  python3 tools/edit_task.py "Merry Christmas" --status done --link https://... --confirm

Dùng chung khoá .finance-key (hoặc biến FINANCE_ADD_KEY).
"""
import argparse, json, os, sys, urllib.error, urllib.request
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("task"); ap.add_argument("--project", default=""); ap.add_argument("--due", default="", help="YYYY-MM-DD")
ap.add_argument("--status", default="", choices=("", "doing", "done")); ap.add_argument("--link", default="")
ap.add_argument("--confirm", action="store_true", help="ghi thật")
a = ap.parse_args()

key = os.environ.get("FINANCE_ADD_KEY", "").strip()
kf = Path(__file__).resolve().parent.parent / ".finance-key"
if not key and kf.exists():
    key = kf.read_text().strip()
if not key:
    sys.exit("Chưa có khoá: chạy deploy/add-finance-key.sh trên máy chủ")
body = {"task": a.task, "project": a.project, "due_date": a.due, "status": a.status, "link": a.link, "confirm": a.confirm}
req = urllib.request.Request(os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/ext/task",
                             data=json.dumps(body).encode(), method="POST",
                             headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
try:
    r = json.load(urllib.request.urlopen(req, timeout=15))
except urllib.error.HTTPError as e:
    try: msg = json.load(e).get("error", "")
    except Exception: msg = ""
    sys.exit(f"Lỗi {e.code}: {msg}")
except OSError as e:
    sys.exit(f"Không kết nối được app: {e}")
print("ĐÃ SỬA" if r["saved"] else "XEM TRƯỚC (chưa sửa)")
print(json.dumps(r, ensure_ascii=False))
