#!/usr/bin/env python3
"""Duyệt kết quả task đã "Báo xong".

  python3 tools/approve.py             liệt kê task đang chờ duyệt (không duyệt gì)
  python3 tools/approve.py 12 15       duyệt đúng các task id này (sau khi Giám đốc đồng ý)

Dùng chung khoá .finance-key (hoặc biến FINANCE_ADD_KEY).
"""
import json, os, sys, urllib.error, urllib.request
from pathlib import Path

ids = [int(x) for x in sys.argv[1:]]
key = os.environ.get("FINANCE_ADD_KEY", "").strip()
kf = Path(__file__).resolve().parent.parent / ".finance-key"
if not key and kf.exists():
    key = kf.read_text().strip()
if not key:
    sys.exit("Chưa có khoá: chạy deploy/add-finance-key.sh trên máy chủ")
req = urllib.request.Request(os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/ext/approve",
                             data=json.dumps({"ids": ids, "confirm": bool(ids)}).encode(), method="POST",
                             headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
try:
    r = json.load(urllib.request.urlopen(req, timeout=15))
except urllib.error.HTTPError as e:
    try: msg = json.load(e).get("error", "")
    except Exception: msg = ""
    sys.exit(f"Lỗi {e.code}: {msg}")
except OSError as e:
    sys.exit(f"Không kết nối được app: {e}")
print(json.dumps(r, ensure_ascii=False, indent=1))
