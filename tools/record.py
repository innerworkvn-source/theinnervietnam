#!/usr/bin/env python3
"""Tạo / sửa task, dự án, khách hàng, đánh dấu đã thu/đã chi hoặc dời hạn thu/chi. Không xoá được. Mặc định CHỈ XEM TRƯỚC.

  python3 tools/record.py task project="Nguyên Gia" title="Video Tết" due_date=2027-01-10 assignee=Ngan
  python3 tools/record.py client --name "ADM" phone=0900000000 --confirm
  python3 tools/record.py paid --name "PVNA" amount=5000000 date=2026-12-23
  python3 tools/record.py due --name "PVNA" amount=5000000 due_date=2027-01-10
  python3 tools/record.py paid --name "Lukita" paid_amount=2000000     (trả một phần, còn lại vẫn chờ)

Dùng chung khoá .finance-key (hoặc biến FINANCE_ADD_KEY).
"""
import argparse, json, os, sys, urllib.error, urllib.request
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("type", choices=("task", "project", "client", "paid", "due")); ap.add_argument("fields", nargs="*", help="khoá=giá trị")
ap.add_argument("--name", default="", help="tên mục cần sửa; bỏ trống là tạo mới"); ap.add_argument("--confirm", action="store_true")
a = ap.parse_args()
fields = dict(x.split("=", 1) for x in a.fields)
for k in ("budget", "amount", "expected_value", "paid_amount"):
    if k in fields:
        fields[k] = int(fields[k])

key = os.environ.get("FINANCE_ADD_KEY", "").strip()
kf = Path(__file__).resolve().parent.parent / ".finance-key"
if not key and kf.exists():
    key = kf.read_text().strip()
if not key:
    sys.exit("Chưa có khoá: chạy deploy/add-finance-key.sh trên máy chủ")
req = urllib.request.Request(os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/ext/record",
                             data=json.dumps({"type": a.type, "name": a.name, "fields": fields, "confirm": a.confirm}).encode(), method="POST",
                             headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
try:
    r = json.load(urllib.request.urlopen(req, timeout=15))
except urllib.error.HTTPError as e:
    try: msg = json.load(e).get("error", "")
    except Exception: msg = ""
    sys.exit(f"Lỗi {e.code}: {msg}")
except OSError as e:
    sys.exit(f"Không kết nối được app: {e}")
print("XEM TRƯỚC (chưa ghi)" if r.get("saved") is False else "ĐÃ GHI")
print(json.dumps(r, ensure_ascii=False))
