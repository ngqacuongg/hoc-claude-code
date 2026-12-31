# /// script
# requires-python = "==3.11.*"
# dependencies = ["numpy<2", "matplotlib"]
# ///
"""Tìm nhịp nystagmus và tính aSPV từ kết quả của trace.py. Đơn vị px/giây, chưa phải độ/giây.

Chạy:  uv run deepvog/aspv.py "<thư mục _trace.csv>" --out "<thư mục kết quả>" [--match Hallpike]

aSPV: trung bình độ lớn SPV của các nhịp trong cửa sổ 5 giây có trung bình cao nhất, cần ít nhất 3 nhịp.
Tính riêng cho hai nguồn: pupil (elip của marker.py) và marker (dấu + của máy), để thấy hai bên lệch nhau bao nhiêu.
Nhịp chỉ được tính (confirmed = 1) khi mắt kia cũng trôi và giật cùng chiều, cùng lúc. Nhiễu do mi mắt
thường chỉ có ở một mắt. Điều kiện này không có trong SOP; bảng vẫn ghi cả giá trị chưa lọc (raw).
Lọc liếc mắt: nystagmus giật lặp lại một chiều, liếc mắt thì giật cả hai chiều. Trong khoảng từ 10 giây trước đến
10 giây sau cửa sổ, số nhịp cùng chiều phải trội hẳn số nhịp ngược chiều (kiểm định dấu, p <= 0,02, tức ít nhất 6 nhịp).
Không đạt thì aspv_px_s để trống, số cũ vẫn ở unfiltered_aspv_px_s. Điều kiện này không có trong SOP; tắt bằng --keep-gaze.
Tách lúc nằm với lúc ngồi dậy: --phases "<bảng mốc.csv>" có các cột video, lying_start, lying_end, sitting_start (giây).
Khoảng đang đổi tư thế bị bỏ, vì lúc đó mắt chuyển động do đầu xoay. Video không có mốc thì không tính.
Chỉ để nghiên cứu và đối chiếu, không thay số liệu của VisualEyes.
"""
import argparse
import csv
from math import comb
from pathlib import Path

import numpy as np

WINDOW, MIN_BEATS = 5.0, 3
MIN_FAST = 3.0        # pha nhanh phải đi ít nhất chừng này px
MIN_SLOW = 0.2        # giây, pha chậm ngắn nhất (5 khung ở 25 khung/giây)
MAX_SLOW = 2.5        # giây, lâu hơn thì coi là liếc mắt rời rạc
AROUND, MAX_P = 10.0, 0.02   # giây quanh cửa sổ, và ngưỡng của kiểm định dấu
SIGNS = {"Up": ("y", -1), "Down": ("y", 1), "ImgLeft": ("x", -1), "ImgRight": ("x", 1)}
OPPOSITE = {"Up": "Down", "Down": "Up", "ImgLeft": "ImgRight", "ImgRight": "ImgLeft"}


def fill(t, z):
    """Nối chỗ mất tối đa 2 khung; chỗ mất dài hơn để trống."""
    z = z.copy()
    bad = np.flatnonzero(~np.isfinite(z))
    for run in np.split(bad, np.flatnonzero(np.diff(bad) > 1) + 1) if len(bad) else []:
        a, b = run[0] - 1, run[-1] + 1
        if len(run) <= 2 and a >= 0 and b < len(z):
            z[run] = np.interp(t[run], [t[a], t[b]], [z[a], z[b]])
    return z


def clean(t, z):
    """Nối chỗ mất ngắn và bỏ gai một khung. Chỉ dùng để tìm nhịp và vẽ, không dùng để tính độ dốc."""
    z = fill(t, z)
    p = np.pad(z, 1, mode="edge")
    m = np.median(np.stack([p[:-2], p[1:-1], p[2:]]), axis=0)
    return np.where(np.isfinite(m), m, z)


def slope(t, z):
    """Độ dốc Theil-Sen: vài khung nhiễu không kéo lệch được."""
    i, j = np.triu_indices(len(t), 1)
    k = float(np.median((z[j] - z[i]) / (t[j] - t[i])))
    return k, float(np.median(np.abs(z - k * t - np.median(z - k * t))))


def beats(t, z):
    """Nhịp có pha nhanh theo chiều dương của z và pha chậm ngay trước đó theo chiều âm."""
    raw, z = fill(t, z), clean(t, z)
    dt = float(np.median(np.diff(t)))
    v = np.diff(z) / dt
    ok = np.isfinite(v)
    if ok.sum() < 25:
        return []
    # Pha chậm chiếm phần lớn thời gian nên trung vị quanh đó là tốc độ trôi. Pha nhanh là chỗ
    # vượt hẳn tốc độ trôi đó, không phải vượt 0, nếu không pha chậm nhanh sẽ bị coi là pha nhanh.
    half = max(3, round(0.6 / dt))
    pad = np.pad(v, half, constant_values=np.nan)
    win = np.lib.stride_tricks.sliding_window_view(pad, 2 * half + 1)
    base = np.full(len(v), np.nan)
    some = np.isfinite(win).sum(1) >= 5
    base[some] = np.nanmedian(win[some], axis=1)
    d = v - base
    ok = np.isfinite(d)
    if not ok.any():
        return []
    noise = 1.4826 * np.median(np.abs(d[ok]))
    limit = max(1.3 / dt, 4 * noise)      # trên 1 px mỗi khung, vì toạ độ dấu + bị làm tròn
    fast = np.where(ok, np.sign(d) * (np.abs(d) > limit), np.nan)   # 1 lên, -1 xuống, 0 chậm, nan mất
    out, end, i = [], 0, 0
    while i < len(v):
        if not np.isfinite(fast[i]):
            end = i + 1
            i += 1
            continue
        if fast[i] == 0:
            i += 1
            continue
        j = i
        while j + 1 < len(v) and fast[j + 1] == fast[i]:
            j += 1
        start, jump = i, z[j + 1] - z[i]
        if jump >= MIN_FAST and MIN_SLOW <= t[start] - t[end] <= MAX_SLOW:
            n = start - end + 1
            cut = 1 if n >= 6 else 0          # khung ở ranh giới thường dính một phần pha nhanh
            s = slice(end + cut, start + 1 - cut)
            k, err = slope(t[s], raw[s])
            drift = -k * (t[start] - t[end])
            if k < 0 and drift >= max(1.0, 0.3 * jump, 2 * err) and drift <= 3 * jump:
                out.append(dict(t_start=t[end], t_fast=t[start], t_end=t[j + 1], spv=-k, jump=jump, fit_error=err))
        end = j + 1
        i = j + 1
    return out


def confirm(b, t, others):
    """Mắt kia (thử lần lượt từng nguồn) có trôi rồi giật cùng chiều trong đúng khoảng của nhịp này không."""
    for x in b:
        x["confirmed"] = 0
        for z in others:
            slow = (t >= x["t_start"]) & (t <= x["t_fast"]) & np.isfinite(z)
            pre = (t >= x["t_fast"] - 0.12) & (t <= x["t_fast"] + 0.001) & np.isfinite(z)
            post = (t >= x["t_end"] - 0.001) & (t <= x["t_end"] + 0.12) & np.isfinite(z)
            if slow.sum() < 4 or pre.sum() < 2 or post.sum() < 2:
                continue
            k, _ = slope(t[slow], z[slow])
            jump = np.median(z[post]) - np.median(z[pre])
            if -k >= 0.3 * x["spv"] and jump >= max(2.0, 0.3 * x["jump"]):
                x["confirmed"] = 1
                break
    return b


def one_way(b, opposite, begin):
    """Xác suất có từng này nhịp cùng chiều nếu chiều giật chỉ là ngẫu nhiên (liếc mắt)."""
    k, m = (sum(begin - AROUND <= y["t_fast"] <= begin + WINDOW + AROUND for y in q) for q in (b, opposite))
    return sum(comb(k + m, i) for i in range(k, k + m + 1)) / 2 ** (k + m)


def aspv(b, opposite=None):
    """Quy tắc 6.2 trong SOP: cửa sổ bắt đầu ở từng nhịp, bằng nhau thì lấy cửa sổ sớm hơn.
    Có opposite (nhịp ngược chiều) thì chỉ xét cửa sổ đạt kiểm định dấu."""
    best = None
    for x in b:
        if opposite is not None and one_way(b, opposite, x["t_start"]) > MAX_P:
            continue
        w = [y["spv"] for y in b if x["t_start"] <= y["t_start"] <= x["t_start"] + WINDOW]
        if len(w) >= MIN_BEATS and (best is None or np.mean(w) > best["aspv"]):
            best = dict(aspv=float(np.mean(w)), begin=x["t_start"], beats_in_window=len(w))
    return best


def load(f):
    rows = list(csv.DictReader(open(f, encoding="utf-8")))
    num = lambda r, c: float(r[c]) if r[c] else np.nan
    out = {}
    for h in dict.fromkeys(r["half"] for r in rows):
        R = [r for r in rows if r["half"] == h]
        good = np.array([r["good"] == "1" for r in R])
        d = {"t": np.array([num(r, "time_s") for r in R]), "good": good}
        for a in "xy":
            d["pupil", a] = np.where(good, [num(r, "pupil_" + a) for r in R], np.nan)
            d["marker", a] = np.array([num(r, "marker_" + a) for r in R])
        out[h] = d
    return out


def plot(f, data, found, res, png, phases):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = [(h, axis) for axis in "yx" for h in data]
    fig, ax = plt.subplots(len(rows), 1, figsize=(16, 2.9 * len(rows)), sharex=True, squeeze=False)
    for a, (h, axis) in zip(ax[:, 0], rows):
        d, names = data[h], [n for n, v in SIGNS.items() if v[0] == axis]
        for src, col in (("marker", "#c08a3e"), ("pupil", "#2c6382")):
            a.plot(d["t"], clean(d["t"], d[src, axis]), color=col, lw=0.8, label={"marker": "dấu + của máy", "pupil": "công cụ"}[src])
        for n in names:
            sign = SIGNS[n][1]
            for b in found[h, "pupil", n]:
                if b["confirmed"]:
                    m = (d["t"] >= b["t_start"]) & (d["t"] <= b["t_fast"])
                    k = -sign * b["spv"]
                    a.plot(d["t"][m], np.nanmedian(d["pupil", axis][m] - k * d["t"][m]) + k * d["t"][m], color="#b3261e", lw=2)
            for w in res[h, "pupil", n]:
                a.axvspan(w["begin"], w["begin"] + WINDOW, color="#2c6382", alpha=0.12)
        for name, begin, end in phases:
            if name:
                a.axvline(begin, color="#444", lw=1, ls="--")
                if np.isfinite(end):
                    a.axvline(end, color="#444", lw=1, ls="--")
                a.text(begin, 0.03, f" {name}", transform=a.get_xaxis_transform(), fontsize=10, color="#444")
        if axis == "y":
            a.invert_yaxis()
        text = ", ".join(f"{n} {sum(b['confirmed'] for b in found[h, 'pupil', n])}" for n in names)
        a.set_title(f"{f.stem[:-6]}  ·  {h}  ·  {'dọc' if axis == 'y' else 'ngang'}  ·  nhịp được hai mắt xác nhận: {text}", fontsize=10)
        a.set_ylabel("px")
        a.grid(alpha=0.3)
    ax[0, 0].legend(loc="upper right")
    ax[-1, 0].set_xlabel("giây")
    fig.tight_layout()
    fig.savefig(png, dpi=70)
    plt.close(fig)
    png.chmod(0o600)


def read_phases(path):
    out = {}
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        if r["lying_start"]:
            a, b, c = (float(r[k]) for k in ("lying_start", "lying_end", "sitting_start"))
            if not a < b < c:
                raise SystemExit(f"mốc sai thứ tự: {r['video']}")
            out[r["video"]] = [("nằm", a, b), ("ngồi", c, np.inf)]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--match", default="", help="chỉ chạy file có chữ này trong tên")
    p.add_argument("--start", type=float, default=0)
    p.add_argument("--end", type=float, default=np.inf)
    p.add_argument("--phases", type=Path, help="bảng mốc nằm và ngồi")
    p.add_argument("--keep-gaze", action="store_true", help="không lọc liếc mắt")
    p.add_argument("--no-plot", action="store_true")
    a = p.parse_args()
    files = [f for f in sorted(a.folder.glob("* *_trace.csv")) if a.match in f.name and not f.name.startswith("Tong hop")]
    if not files:
        p.error("không thấy file _trace.csv nào khớp")
    marks = read_phases(a.phases) if a.phases else None
    if marks is not None:
        files = [f for f in files if f.stem[:-6] in marks]
        if not files:
            p.error("không video nào có mốc")
    a.out.mkdir(parents=True, exist_ok=True)
    table, every = [], []
    for f in files:
        data = load(f)
        found, res = {}, {}
        phases = marks[f.stem[:-6]] if marks is not None else [("", a.start, a.end)]
        for phase, begin, end in phases:
            extra = {"phase": phase} if phase else {}
            for h, d in data.items():
                keep = (d["t"] >= begin) & (d["t"] <= end)
                for src in ("pupil", "marker"):
                    got = {}
                    for name, (axis, sign) in SIGNS.items():
                        b = beats(d["t"][keep], sign * d[src, axis][keep])
                        others = [sign * fill(o["t"], o[q, axis])[keep] for g, o in data.items() if g != h and len(o["t"]) == len(d["t"]) for q in ("pupil", "marker")]
                        got[name] = confirm(b, d["t"][keep], others)
                    for name, b in got.items():
                        yes = [x for x in b if x["confirmed"]]
                        opposite = [x for x in got[OPPOSITE[name]] if x["confirmed"]]
                        plain, raw = aspv(yes), aspv(b)
                        r = plain if a.keep_gaze else aspv(yes, opposite)
                        found.setdefault((h, src, name), []).extend(b)
                        res.setdefault((h, src, name), []).extend([r] if r else [])
                        every += [dict(video=f.stem[:-6], **extra, half=h, source=src, direction=name, **{k: round(float(v), 3) for k, v in x.items()}) for x in b]
                        table.append(dict(video=f.stem[:-6], **extra, half=h, source=src, direction=name, tracked_percent=round(100 * float(np.isfinite(d[src, SIGNS[name][0]][keep]).mean()), 1),
                                          beats=len(yes), aspv_px_s=round(r["aspv"], 2) if r else "", begin_s=round(r["begin"], 2) if r else "",
                                          beats_in_window=r["beats_in_window"] if r else "", peak_spv_px_s=round(max(x["spv"] for x in yes), 2) if yes else "",
                                          opposite_beats=len(opposite), one_way_p=round(one_way(yes, opposite, (r or plain)["begin"]), 4) if plain else "",
                                          unfiltered_aspv_px_s=round(plain["aspv"], 2) if plain else "", raw_beats=len(b), raw_aspv_px_s=round(raw["aspv"], 2) if raw else ""))
        if not a.no_plot:
            plot(f, data, found, res, a.out / f"{f.stem[:-6]}_aspv.png", phases)
    for name, rows in (("Tong hop_aspv.csv", table), ("Tung nhip_aspv.csv", every)):
        if rows:
            with open(a.out / name, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, rows[0])
                w.writeheader()
                w.writerows(rows)
            (a.out / name).chmod(0o600)
    print(f"{len(files)} video. Bảng: {a.out / 'Tong hop_aspv.csv'}")


if __name__ == "__main__":
    main()
