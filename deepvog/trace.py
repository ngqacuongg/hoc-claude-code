# /// script
# requires-python = "==3.11.*"
# dependencies = ["opencv-python-headless<4.11", "numpy<2"]
# ///
"""Đo vị trí mắt và cỡ đồng tử ở từng khung, cho cả thư mục video.

Chạy:  uv run deepvog/trace.py "<thư mục video>" --out "<thư mục kết quả>"

Mỗi video ra một <tên>_trace.csv, đơn vị pixel, chưa đổi sang độ và chưa lọc.
Chạy lại thì bỏ qua video đã đo. good = 1: elip đủ tin để dùng.
Từ 3 video thì mỗi nhân máy đo một video; ít hơn thì các nhân chia nhau khung của từng video. Số liệu giống hệt nhau.
"""
import argparse
import csv
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import islice
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent))
from marker import MIN_SUPPORT, crops, measure  # noqa: E402

COLS = ["frame", "time_s", "half", "good", "pupil_x", "pupil_y", "pupil_diameter", "marker_x", "marker_y", "support", "wobble"]


def one(job):
    i, h, g, limit = job
    cv2.setNumThreads(1)
    r, e = measure(g, limit)
    return dict(r, frame=i, half=h, good=int(bool(e) and r["support"] >= MIN_SUPPORT and r["wobble"] <= limit))


def trace(path, out, limit=4, pool=None):
    cap = cv2.VideoCapture(str(path))
    fps, total = cap.get(cv2.CAP_PROP_FPS) or 25, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    jobs = ((i, h, cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), limit) for i, hs in crops(path, lambda i: True) for h, x in hs.items())
    rows = []
    if pool:
        while part := list(islice(jobs, 400)):      # từng đợt, để không giữ cả video trong bộ nhớ
            rows += pool.map(one, part, chunksize=10)
            print(f"khung {part[-1][0] + 1}/{total}", flush=True)
    else:
        rows = list(map(one, jobs))
    for r in rows:
        r["time_s"] = round(r["frame"] / fps, 3)
    f = out / f"{path.stem}_trace.csv"
    tmp = f.with_suffix(".tmp")             # ghi xong mới đổi tên, để file dở không bị coi là đã đo
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.chmod(0o600)
    tmp.rename(f)
    n = max(len(rows), 1)
    return f"{100 * sum(r['good'] for r in rows) / n:5.0f}%  {100 * sum('marker_x' in r for r in rows) / n:5.0f}%  {path.name}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 3))
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    vids = [v for v in a.folder.glob("*.mp4") if not (a.out / f"{v.stem}_trace.csv").exists()]
    vids.sort(key=lambda v: ("Hallpike" not in v.name, -v.stat().st_size))
    print(f"{len(vids)} video cần đo\ntin được  có dấu +", flush=True)
    with ProcessPoolExecutor(a.jobs) as ex:
        if len(vids) < 3:
            for v in vids:
                print(trace(v, a.out, pool=ex), flush=True)
            return
        jobs = {ex.submit(trace, v, a.out): v for v in vids}
        for j in as_completed(jobs):
            try:
                print(j.result(), flush=True)
            except Exception as err:
                print(f"LỖI  {jobs[j].name}: {err}", flush=True)


if __name__ == "__main__":
    main()
