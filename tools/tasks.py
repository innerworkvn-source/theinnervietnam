#!/usr/bin/env python3
"""Liệt kê task của một dự án (chỉ đọc).

  python3 tools/tasks.py "Nguyên Gia"          task chưa xong
  python3 tools/tasks.py "Nguyên Gia" --all    gồm cả task đã xong
"""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path


def call(path, data, ctype="application/json"):
    key = os.environ.get("FINANCE_ADD_KEY", "").strip()
    kf = Path(__file__).resolve().parent.parent / ".finance-key"
    if not key and kf.exists():
        key = kf.read_text().strip()
    if not key:
        sys.exit("Chưa có khoá: chạy deploy/add-finance-key.sh trên máy chủ")
    req = urllib.request.Request(os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/") + path, data=data, method="POST",
                                 headers={"Content-Type": ctype, "Authorization": "Bearer " + key})
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        try: msg = json.load(e).get("error", "")
        except Exception: msg = ""
        sys.exit(f"Lỗi {e.code}: {msg}")
    except OSError as e:
        sys.exit(f"Không kết nối được app: {e}")

ap = argparse.ArgumentParser()
ap.add_argument("project"); ap.add_argument("--all", action="store_true")
a = ap.parse_args()
r = call("/api/ext/tasks", json.dumps({"project": a.project, "all": a.all}).encode())
print(f"{r['project']}: {len(r['tasks'])} task")
for i, t in enumerate(r["tasks"], 1):
    print(f"{i}. [{'xong' if t['status'] == 'done' else 'mở'}] {t['title']} · {t['assignee'] or 'chưa giao'} · {t['due_date'] or 'chưa có hạn'}")
