#!/usr/bin/env python3
"""Thêm một khoản thu/chi qua khoá chỉ-thêm. Mặc định CHỈ XEM NHÁP; thêm --confirm mới ghi (sau khi Giám đốc đồng ý).

  python3 tools/add_finance.py chi 500000 --category "Tiền in" --project "Nguyên Gia"
  python3 tools/add_finance.py thu 3000000 --planned --date 2026-12-31 --confirm

Khoá lấy từ biến môi trường FINANCE_ADD_KEY hoặc file .finance-key cạnh thư mục tools (không đưa lên git).
"""
import argparse, json, os, sys, urllib.error, urllib.request
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("kind", choices=("thu", "chi")); ap.add_argument("amount", type=int, help="số tiền (đồng)")
ap.add_argument("--category", default=""); ap.add_argument("--project", default=""); ap.add_argument("--note", default="")
ap.add_argument("--date", default="", help="YYYY-MM-DD: ngày thu/chi, hoặc hạn nếu --planned (mặc định hôm nay)")
ap.add_argument("--planned", action="store_true", help="chưa thu / chưa chi"); ap.add_argument("--type", default="", choices=("", "interest", "tax"))
ap.add_argument("--confirm", action="store_true", help="ghi thật")
a = ap.parse_args()

key = os.environ.get("FINANCE_ADD_KEY", "").strip()
kf = Path(__file__).resolve().parent.parent / ".finance-key"
if not key and kf.exists():
    key = kf.read_text().strip()
if not key:
    sys.exit("Chưa có khoá: chạy deploy/add-finance-key.sh trên máy chủ")
body = {"kind": "income" if a.kind == "thu" else "expense", "amount": a.amount, "category": a.category, "project": a.project,
        "note": a.note, "date": a.date, "status": "planned" if a.planned else "paid", "exp_type": a.type, "confirm": a.confirm}
req = urllib.request.Request(os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/ext/finance",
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
print("ĐÃ GHI" if r["saved"] else "BẢN NHÁP (chưa ghi)")
print(json.dumps(r["draft"], ensure_ascii=False))
for x in r["similar"]:
    print("Cảnh báo có khoản cùng số tiền:", json.dumps(x, ensure_ascii=False))
