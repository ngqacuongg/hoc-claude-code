# /// script
# requires-python = "==3.11.*"
# dependencies = ["opencv-python-headless<4.11", "numpy<2"]
# ///
"""Nhãn tay cho tâm đồng tử: tạo trang chấm, rồi so nhãn với dấu + của máy và với marker.py.

Tạo:  uv run deepvog/label.py make "<thư mục video đã chạy marker.py>" --out "<trang.html>"
So:   uv run deepvog/label.py score "<trang>_labels.json" --key "<trang>_key.csv"

Trang và khoá chứa dữ liệu mắt: để ngoài repo, không đăng.
"""
import argparse
import base64
import csv
import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from marker import crops, erase_marker, find_marker  # noqa: E402

# Lấy nhiều khung đang tranh cãi, kèm khung "ok" và khung không dấu + để đối chứng.
SHARE = dict(off=0.4, unsure=0.2, ok=0.25, no_marker=0.1, no_pupil=0.05)
KEY = ["id", "repeat_of", "video", "half", "frame", "time_s", "status", "marker_x", "marker_y", "pupil_x", "pupil_y", "wobble"]


def spread(rows, n):
    """n khung rải đều theo thời gian."""
    return [rows[int((k + 0.5) * len(rows) / n)] for k in range(min(n, len(rows)))]


def choose(folder, total):
    """Chia đều số khung cho từng mắt của từng video trong mỗi nhóm trạng thái."""
    groups = defaultdict(dict)
    for f in sorted(folder.glob("*_marker.csv")):
        video = f.name[:-len("_marker.csv")] + ".mp4"
        if not (folder / video).is_file():
            continue
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if r["status"] == "no_pupil" and not r["marker_x"]:
                continue                      # nhắm mắt hoặc không có mắt
            r["video"] = video
            groups[r["status"]].setdefault((video, r["half"]), []).append(r)
    picked = []
    for status, share in SHARE.items():
        g, want = groups[status], round(total * share)
        n = dict.fromkeys(g, 0)
        while sum(n.values()) < want:
            free = [k for k in g if n[k] < len(g[k])]
            if not free:
                break
            n[min(free, key=lambda k: n[k])] += 1
        for k in g:
            picked += spread(g[k], n[k])
    have = {(r["video"], r["half"], r["frame"]) for r in picked}
    rest = [r for s in ("ok", "off", "unsure") for g in groups[s].values() for r in g
            if (r["video"], r["half"], r["frame"]) not in have]
    random.Random(1).shuffle(rest)            # nhóm nào thiếu khung thì bù bằng khung khác
    return picked + rest[:max(0, total - len(picked))]


def make(a):
    unique = a.count - a.repeat
    rows = choose(a.folder, unique)
    if len(rows) < max(3 * a.repeat, 1):
        sys.exit("Không đủ khung. Chạy marker.py trên thư mục này trước.")
    random.Random(2).shuffle(rows)
    # Khung lặp lấy ở phần ba đầu, đặt vào phần ba cuối, để đo độ ổn định của chính người chấm.
    order = [(r, None) for r in rows]
    for k, i in enumerate(random.Random(3).sample(range(len(rows) // 3), a.repeat)):
        order.insert(len(order) - round(k * len(rows) / 3 / max(a.repeat, 1)), (rows[i], i + 1))
    need, img = defaultdict(set), {}
    for r in rows:
        need[r["video"]].add(int(r["frame"]))
    for v, fr in need.items():
        for i, halves in crops(a.folder / v, fr.__contains__):
            for h, x in halves.items():
                g = cv2.cvtColor(x, cv2.COLOR_BGR2GRAY)
                mk = find_marker(g)
                img[v, h, i] = erase_marker(g, mk) if mk else g
    pics = [img[r["video"], r["half"], int(r["frame"])] for r, _ in order]
    if len({p.shape for p in pics}) > 1:
        sys.exit("Các video có cỡ khung khác nhau, hãy tách thư mục.")
    b64 = [base64.b64encode(cv2.imencode(".png", p)[1].tobytes()).decode() for p in pics]
    data = dict(set=hashlib.sha256("".join(b64).encode()).hexdigest()[:12], name=a.out.stem,
                size=[pics[0].shape[1], pics[0].shape[0]], images=b64)
    page = (Path(__file__).parent / "label.html").read_text(encoding="utf-8")
    slot = '<script id="data" type="application/json">null</script>'
    assert page.count(slot) == 1
    page = page.replace(slot, slot.replace("null", json.dumps(data).replace("<", "\\u003c")))
    key = a.out.with_name(a.out.stem + "_key.csv")
    a.out.write_text(page, encoding="utf-8")
    with open(key, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, ["set"] + KEY, extrasaction="ignore")
        w.writeheader()
        for i, (r, rep) in enumerate(order, 1):
            w.writerow({**r, "set": data["set"], "id": i, "repeat_of": rep or ""})
    for f in (a.out, key):
        f.chmod(0o600)
    n = defaultdict(int)
    for r in rows:
        n[r["status"]] += 1
    print(f"{len(order)} khung ({len(rows)} khác nhau, {a.repeat} lặp lại) từ {len(need)} video: {dict(n)}")
    print(f"Trang: {a.out}\nKhoá (đừng mở trước khi chấm xong): {key}")


def med(v):
    return f"{np.median(v):6.2f} {np.percentile(v, 95):6.2f}" if len(v) else "     -      -"


def score(a):
    lab = json.loads(a.labels.read_text(encoding="utf-8"))
    key = {int(r["id"]): r for r in csv.DictReader(open(a.key, encoding="utf-8"))}
    if {r["set"] for r in key.values()} != {lab["set"]}:
        sys.exit("Nhãn và khoá không cùng một bộ ảnh.")
    L = {x["id"]: x for x in lab["labels"]}
    rows, other = [], []
    for i, x in L.items():
        k = key[i]
        r = dict(k, skip=int(bool(x.get("skip"))))
        if not r["skip"]:
            r.update(hand_x=x["x"], hand_y=x["y"], gap=x["gap"])
            for who in ("marker", "pupil"):
                if k[who + "_x"]:
                    dx, dy = float(k[who + "_x"]) - x["x"], float(k[who + "_y"]) - x["y"]
                    r.update({who + "_dy": round(dy, 2), who + "_error": round(float(np.hypot(dx, dy)), 2)})
            if not x["circle"]:               # tâm đổi bao nhiêu nếu giả định đồng tử tròn
                p = np.array(x["pts"])
                c = np.linalg.lstsq(np.c_[p, np.ones(len(p))], (p ** 2).sum(1), rcond=None)[0][:2] / 2
                other.append(float(np.hypot(*(c - [x["x"], x["y"]]))))
        rows.append(r)
    out = a.labels.with_name(a.labels.stem + "_score.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, ["set"] + KEY + ["skip", "hand_x", "hand_y", "gap", "marker_dy", "marker_error", "pupil_dy", "pupil_error"])
        w.writeheader()
        w.writerows(rows)
    out.chmod(0o600)
    ok = [r for r in rows if not r["skip"]]
    print(f"Đã chấm {len(ok)} khung, bỏ {len(rows) - len(ok)}, chưa làm {len(key) - len(rows)}.")
    pairs = [np.hypot(L[i]["x"] - L[j]["x"], L[i]["y"] - L[j]["y"]) for i in L if key[i]["repeat_of"]
             for j in [int(key[i]["repeat_of"])] if j in L and not L[i].get("skip") and not L[j].get("skip")]
    print(f"Người chấm lặp lại {len(pairs)} khung, hai lần cách nhau (giữa, p95): {med(pairs)} px")
    print(f"Tâm đổi nếu coi đồng tử là hình tròn (giữa, p95): {med(other)} px")
    one = [r for r in ok if not r["repeat_of"]]
    print("\nSai số so với nhãn tay, px        dấu + của máy      marker.py")
    print("                              n   giữa    p95     n   giữa    p95")

    def line(name, R):
        m, p = ([r[w] for r in R if w in r] for w in ("marker_error", "pupil_error"))
        print(f"{name[:28]:28} {len(m):3} {med(m)}   {len(p):3} {med(p)}")
    line("tất cả", one)
    line("thấy gần đủ bờ (hở < 120°)", [r for r in one if r["gap"] < 120])
    line("bị che nhiều (hở >= 120°)", [r for r in one if r["gap"] >= 120])
    for s in SHARE:
        line("marker.py ghi " + s, [r for r in one if r["status"] == s])
    for v in sorted({(r["video"], r["half"]) for r in one}):
        line(f"{v[0][:20]} {v[1]}", [r for r in one if (r["video"], r["half"]) == v])
    j = [r for r in one if r["status"] in ("ok", "off") and "marker_error" in r]
    c = lambda s, far: sum(r["status"] == s and (r["marker_error"] > a.limit) == far for r in j)
    print(f"\nTheo nhãn tay, máy lệch quá {a.limit:g} px:  báo đúng {c('off', True)}, báo nhầm {c('off', False)}, bỏ sót {c('ok', True)}, yên đúng {c('ok', False)}")
    print("Khung được chọn có chủ ý nên đây không phải tỉ lệ lệch của cả video.")
    print(f"Chi tiết: {out}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    m = s.add_parser("make")
    m.add_argument("folder", type=Path)
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--count", type=int, default=100)
    m.add_argument("--repeat", type=int, default=10)
    c = s.add_parser("score")
    c.add_argument("labels", type=Path)
    c.add_argument("--key", type=Path, required=True)
    c.add_argument("--limit", type=float, default=4)
    a = p.parse_args()
    if a.cmd == "make":
        if a.repeat < 0 or a.count <= a.repeat:
            p.error("--count phải lớn hơn --repeat")
        make(a)
    else:
        score(a)


if __name__ == "__main__":
    main()
