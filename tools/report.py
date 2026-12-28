#!/usr/bin/env python3
"""Báo cáo tình hình công ty (chỉ đọc) qua khoá báo cáo. Không sửa được dữ liệu nào.

  python3 tools/report.py          in bản tóm tắt dễ đọc
  python3 tools/report.py --json   in dữ liệu thô (JSON)

Khoá lấy từ biến môi trường REPORT_API_KEY hoặc file .report-key cạnh thư mục tools (không đưa lên git).
Địa chỉ app: biến APP_URL (mặc định http://127.0.0.1:8000).
"""
import json, os, sys, urllib.error, urllib.request
from pathlib import Path

key = os.environ.get("REPORT_API_KEY", "").strip()
kf = Path(__file__).resolve().parent.parent / ".report-key"
if not key and kf.exists():
    key = kf.read_text().strip()
if not key:
    sys.exit("Chưa có khoá: đặt REPORT_API_KEY hoặc tạo file .report-key")
url = os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/ext/report"
try:
    d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer " + key}), timeout=15))
except urllib.error.HTTPError as e:
    sys.exit(f"Lỗi {e.code}: khoá sai, hoặc máy chủ chưa bật khoá báo cáo (REPORT_API_KEY)")
except OSError as e:
    sys.exit(f"Không kết nối được app: {e}")
if "--json" in sys.argv:
    print(json.dumps(d, ensure_ascii=False, indent=1))
    sys.exit(0)

m = lambda n: f"{int(round(n)):,}".replace(",", ".") + " đ"
ST = {"todo": "Chưa làm", "doing": "Đang làm", "blocked": "Nghẽn", "done": "Xong"}
t, f, p, c = d["tasks"], d["finance"], d["projects"], d["clients"]
print(f"BÁO CÁO CÔNG TY – {d['as_of']}  (nhân sự đang hoạt động: {d['team']['active_members']})")
print("\nDỰ ÁN: " + (", ".join(f"{k} {v}" for k, v in p["by_status"].items()) or "chưa có"))
for x in p["active"]:
    print(f"  - {x['name']}: {x['done']}/{x['tasks']} task xong" + (f", {x['overdue']} trễ hạn" if x["overdue"] else "") + (f", hạn {x['end_date']}" if x["end_date"] else ""))
print("\nTASK: " + (", ".join(f"{ST.get(k, k)} {v}" for k, v in t["by_status"].items()) or "chưa có") + f" · chờ duyệt {t['pending_approval']} · xong trong tháng {t['completed_this_month']} · giờ làm tháng {d['hours_this_month']:g}")
if t.get("done_today") is not None:
    print(f"  Xong hôm nay: {len(t['done_today'])}")
    for x in t["done_today"]:
        print(f"   • {x['title']} [{x['project'] or '-'}] {x['assignee'] or 'chưa giao'}")
for title, key_ in (("Trễ hạn", "overdue"), ("Đang nghẽn", "blocked"), ("Sắp đến hạn (3 ngày)", "due_soon")):
    if t[key_]:
        print(f"  {title}:")
        for x in t[key_][:10]:
            print(f"   • {x['title']} [{x['project'] or '-'}] {x['assignee'] or 'chưa giao'} {x['due_date']}" + (f" – {x['blocked_reason']}" if key_ == "blocked" and x["blocked_reason"] else ""))
print("\nKHÁCH HÀNG: " + (", ".join(f"{k} {v['count']}" for k, v in c["by_stage"].items()) or "chưa có") + (f" · cần liên hệ lại {len(c['follow_up_due'])}" if c["follow_up_due"] else ""))
print(f"\nTÀI CHÍNH: thu tháng này {m(f['income_paid_this_month'])}, chi tháng này {m(f['expense_paid_this_month'])}")
print(f"  Tổng đã thu {m(f['income_paid_total'])}, tổng đã chi {m(f['expense_paid_total'])}")
print(f"  Công nợ phải thu {m(f['receivable'])} (quá hạn {m(f['receivable_overdue'])}); phải chi {m(f['payable'])} (quá hạn {m(f['payable_overdue'])})")
for title, st in (("Đã thu trong tháng", "paid"), ("Còn phải thu (đến hạn tháng này hoặc quá hạn)", "planned")):
    items = [x for x in f.get("income_items", []) if x["status"] == st]
    print(f"\n  {title}: {m(sum(x['amount'] for x in items))}")
    for x in items:
        print(f"   • {x['client'] or '(không gắn khách)'} – {x['project'] or 'Chung'}: {m(x['amount'])} ({x['category'] or '-'}, {x['date']})")
for title, st in (("Cần chi (chưa trả)", "planned"), ("Đã chi", "paid")):
    items = [x for x in f.get("expense_items", []) if x["status"] == st]
    print(f"\n  {title}: {m(sum(x['amount'] for x in items))}")
    for x in items:
        print(f"   • {x['category'] or 'Chưa phân loại'}" + (f" – {x['staff']}" if x["staff"] else "") + (f" [{x['project']}]" if x["project"] else "") + f": {m(x['amount'])} ({x['date'] or 'chưa có hạn'})")
pl = f.get("pnl_month")
if pl:
    print(f"\n  P&L tháng {pl['m']}:")
    for label, k in (("Doanh thu", "revenue"), ("Giá vốn", "cogs"), ("Chi cố định", "fixed"), ("Chi khác", "other"), ("Lãi vay, thuế", "fin"), ("Lãi/lỗ", "profit"), ("Tiền vào", "cash_in"), ("Tiền ra", "cash_out")):
        print(f"   {label}: {m(pl[k]) if pl[k] >= 0 else '-' + m(-pl[k])}")
