#!/usr/bin/env python3
"""Đính một file (báo giá, hợp đồng…) vào khách hàng.

  python3 tools/attach.py "Phước Mỹ An" /duong/dan/bao-gia.pdf [--name "Báo giá.pdf"]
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
ap.add_argument("client"); ap.add_argument("file"); ap.add_argument("--name", default="")
a = ap.parse_args()
p = Path(a.file)
q = urllib.parse.urlencode({"client": a.client, "name": a.name or p.name})
r = call("/api/ext/client-file?" + q, p.read_bytes(), "application/octet-stream")
print(f"ĐÃ ĐÍNH: {r['filename']} ({r['size']} byte)")
