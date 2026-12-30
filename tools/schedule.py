#!/usr/bin/env python3
"""Nhập lịch đăng bài thành task. Mặc định CHỈ XEM TRƯỚC; thêm --confirm mới ghi.

  python3 tools/schedule.py "Pink Garden" lich.txt [--assignee Ngan] [--confirm]

Mỗi dòng: YYYY-MM-DD | Ảnh hoặc Video | nội dung bài. Tên task: "dd/mm (Ảnh): nội dung", hạn là ngày đăng.
"""
import argparse, json, subprocess, sys
from datetime import date
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("project"); ap.add_argument("file"); ap.add_argument("--assignee", default=""); ap.add_argument("--confirm", action="store_true")
a = ap.parse_args()
posts = []
for n, line in enumerate(Path(a.file).read_text(encoding="utf-8").splitlines(), 1):
    if not line.strip():
        continue
    try:
        day, kind, text = (x.strip() for x in line.split("|", 2))
        d = date.fromisoformat(day)
        if not kind or not text:
            raise ValueError
    except ValueError:
        sys.exit(f"Dòng {n} sai định dạng (YYYY-MM-DD | Ảnh/Video | nội dung): {line}")
    posts.append([f"project={a.project}", f"title={d:%d/%m} ({kind}): {text}", f"due_date={day}"] + ([f"assignee={a.assignee}"] if a.assignee else []))
if not posts:
    sys.exit("Không có dòng nào")


def record(fields, confirm):
    r = subprocess.run([sys.executable, str(Path(__file__).with_name("record.py")), "task", *fields] + (["--confirm"] if confirm else []),
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{fields[1][6:]}: {r.stderr.strip()}" + ("\n(các dòng trước đó đã ghi)" if confirm else "\n(chưa ghi gì)"))


for f in posts:  # kiểm tra hết trước, để lỗi thì không ghi dở dang
    record(f, False)
for f in posts:
    if a.confirm:
        record(f, True)
    print(f[1][6:])
print(f"{'ĐÃ TẠO' if a.confirm else 'XEM TRƯỚC (chưa ghi)'}: {len(posts)} task")
