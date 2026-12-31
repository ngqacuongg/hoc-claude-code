# /// script
# requires-python = "==3.11.*"
# dependencies = ["opencv-python-headless<4.11", "numpy<2"]
# ///
"""Tìm khung hình mà dấu + của máy VisualEyes lệch khỏi tâm đồng tử.

  uv run deepvog/marker.py "video.mp4"            # một hay nhiều video
  uv run deepvog/marker.py "thư mục chứa video"   # xếp hạng cả thư mục

Tâm đồng tử lấy bằng khớp elip cổ điển (không dùng AI), nên đây là công cụ SÀNG LỌC:
khung bị báo cần người xem lại, chưa phải bằng chứng máy sai.
"""
import argparse, csv, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2
import numpy as np

ARM = 5            # dấu + dài 11 px, nét 1 px
MIN_SUPPORT = 0.65  # tỉ lệ tia nhìn thấy bờ đồng tử để tin elip
MAX_JUMP = 0.06     # đường kính lệch quá 6% so với các khung quanh đó thì elip hỏng
COLS = ["frame", "time_s", "half", "status", "offset_px", "dx", "dy", "marker_x", "marker_y",
        "pupil_x", "pupil_y", "pupil_diameter", "support", "wobble"]


def disk(n):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))


def find_marker(g):
    """Tâm dấu +: cả hai nét đều sáng trắng, còn ít nhất hai góc giữa các nét thì tối hơn."""
    line = np.ones(2 * ARM - 1, np.uint8)
    both = np.minimum(cv2.erode(g, line[None]), cv2.erode(g, line[:, None])).astype(int)
    p = np.pad(g.astype(int), 2, mode="edge")
    corner = np.sort([p[:-4, :-4], p[:-4, 4:], p[4:, :-4], p[4:, 4:]], axis=0)[1]
    score = np.where(both > 190, both - corner, 0)
    score[:ARM], score[-ARM:], score[:, :ARM], score[:, -ARM:] = 0, 0, 0, 0
    y, x = np.unravel_index(score.argmax(), score.shape)
    return (float(x), float(y)) if score[y, x] > 60 else None


def erase_marker(g, m):
    mask = np.zeros_like(g)
    x, y = map(int, m)
    mask[y, x - ARM:x + ARM + 1] = mask[y - ARM:y + ARM + 1, x] = 1
    return cv2.inpaint(g, cv2.dilate(mask, np.ones((3, 3), np.uint8)), 2, cv2.INPAINT_TELEA)


def radial_error(pts, e):
    """Khoảng cách (px, gần đúng) từ mỗi điểm tới đường elip."""
    (cx, cy), (a, b), t = e
    t = np.deg2rad(t)
    d = pts - [cx, cy]
    q = np.hypot((d @ [np.cos(t), np.sin(t)]) / (a / 2), (d @ [-np.sin(t), np.cos(t)]) / (b / 2))
    return np.abs(q - 1) * (a + b) / 4


def plausible(e, r):
    (_, (a, b), _) = e
    return np.isfinite([*e[0], a, b]).all() and min(a, b) > 0.7 * max(a, b) and 0.6 * r < (a + b) / 4 < 1.4 * r


def find_pupil(g):
    """Trả về (elip, support, wobble). Thử nhiều vùng tối vì đồng tử hay dính với lông mi
    hoặc nằm cạnh góc tối của gọng kính, rồi lấy elip có bờ rõ dài nhất và lòng tối nhất."""
    blur = cv2.GaussianBlur(g, (5, 5), 0)
    level = float(np.percentile(blur, 1)) + 30
    m = cv2.morphologyEx((blur < level).astype(np.uint8), cv2.MORPH_CLOSE, disk(19))
    seeds, best, top = [], (None, 0.0, 0.0), 0
    for size in (45, 31, 17):
        n, _, st, cen = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_OPEN, disk(size)))
        for i in sorted(range(1, n), key=lambda k: -st[k, 4])[:3]:
            c, r = cen[i], np.sqrt(st[i, 4] / np.pi)
            if not (300 < st[i, 4] < 18000 and 0.4 < st[i, 2] / st[i, 3] < 2.5):
                continue
            if any(np.hypot(*(c - c2)) < 6 and abs(r - r2) < 0.15 * r for c2, r2 in seeds):
                continue
            seeds.append((c, r))
            e, sup, wob = fit_edge(blur, c, r)
            if e is None:
                continue
            inside = np.zeros_like(g)
            cv2.ellipse(inside, e, 1, -1)
            score = sup * sum(e[1]) * (blur[inside > 0] < level).mean() ** 2
            if score > top:
                best, top = (e, sup, wob), score
    return best


def fit_edge(blur, c, r, rays=90, tries=250):
    """Dò bờ đồng tử theo tia từ tâm c rồi khớp bằng RANSAC, nên vệt phản chiếu,
    đốm LED và mi mắt che một phần chỉ là điểm ngoại lai."""
    fail = None, 0.0, 0.0
    th = np.linspace(0, 2 * np.pi, rays, endpoint=False)
    rad = np.arange(0.4 * r, 1.6 * r + 4, 0.5)
    X, Y = c[0] + np.outer(np.cos(th), rad), c[1] + np.outer(np.sin(th), rad)
    v = cv2.remap(blur.astype(np.float32), X.astype(np.float32), Y.astype(np.float32), cv2.INTER_LINEAR,
                  borderMode=cv2.BORDER_REPLICATE)
    slope = v[:, 4:] - v[:, :-4]          # sáng dần từ trong ra ngoài, trên 2 px
    pts, ray = [], []
    for k in range(rays):
        s = slope[k].copy()
        for _ in range(3):                # giữ ba bờ rõ nhất trên mỗi tia
            j = int(s.argmax())
            if s[j] < 8:
                break
            pts.append((X[k, j + 2], Y[k, j + 2]))
            ray.append(k)
            s[max(0, j - 6):j + 7] = 0
    if len(set(ray)) < rays // 3:
        return fail
    pts, ray = np.array(pts, np.float32), np.array(ray)
    rng, best, hit = np.random.default_rng(0), 0, None
    for _ in range(tries):
        e = cv2.fitEllipseDirect(pts[rng.choice(len(pts), 6, replace=False)])
        if plausible(e, r):
            ok = radial_error(pts, e) < 1.5
            k = len(np.unique(ray[ok]))
            if k > best:
                best, hit = k, ok
    if hit is None or hit.sum() < 12:
        return fail
    for _ in range(3):
        e = cv2.fitEllipse(pts[hit])
        if not plausible(e, r):
            return fail
        hit = radial_error(pts, e) < 1.5
        if hit.sum() < 12:
            return fail
    # wobble: tâm xê dịch bao nhiêu nếu mất một phần tư bờ. Mi che nhiều thì số này lớn.
    P, R, wob = pts[hit], ray[hit], 0.0
    for q in range(8):
        keep = (R - q * rays // 8) % rays >= rays // 4
        if keep.sum() < 12:
            return e, len(np.unique(R)) / rays, 99.0
        e2 = cv2.fitEllipse(P[keep])
        wob = max(wob, float(np.hypot(e2[0][0] - e[0][0], e2[0][1] - e[0][1])))
    return e, len(np.unique(R)) / rays, min(wob, 99.0)


def measure(g, limit):
    mk = find_marker(g)
    e, sup, wob = find_pupil(erase_marker(g, mk) if mk else g)
    r = dict(support=round(sup, 2), wobble=round(wob, 2))
    if mk:
        r.update(marker_x=mk[0], marker_y=mk[1])
    if e:
        r.update(pupil_x=round(e[0][0], 2), pupil_y=round(e[0][1], 2), pupil_diameter=round(sum(e[1]) / 2, 1))
    if e and mk:
        dx, dy = mk[0] - e[0][0], mk[1] - e[0][1]
        r.update(dx=round(dx, 2), dy=round(dy, 2), offset_px=round(float(np.hypot(dx, dy)), 2))
    if not e:
        r["status"] = "no_pupil"
    elif sup < MIN_SUPPORT or wob > limit:
        r["status"] = "unsure"
    elif not mk:
        r["status"] = "no_marker"
    elif r["offset_px"] <= limit:
        r["status"] = "ok"
    else:                                 # chỉ báo khi độ lệch vượt hẳn sai số của chính elip
        r["status"] = "off" if r["offset_px"] - wob > limit else "unsure"
    return r, e


def drop_size_jumps(rows, span=2.0):
    """Đồng tử không thể to hay nhỏ đột ngột: khung nào vậy là elip bắt nhầm mi mắt hoặc vệt sáng."""
    good = [r for r in rows if r["status"] in ("ok", "off")]
    t = np.array([r["time_s"] for r in good])
    d = np.array([r["pupil_diameter"] for r in good])
    for r, ti, di in zip(good, t, d):
        m = np.median(d[np.abs(t - ti) <= span])
        if abs(di - m) > MAX_JUMP * m:
            r["status"] = "unsure"


def draw(f, r, e, half):
    t = cv2.resize(f, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    s = lambda x, y: (round(x * 2 + 1), round(y * 2 + 1))
    cv2.ellipse(t, (s(*e[0]), (e[1][0] * 2, e[1][1] * 2), e[2]), (0, 255, 0), 1)
    cv2.circle(t, s(*e[0]), 3, (0, 255, 0), -1)
    cv2.circle(t, s(r["marker_x"], r["marker_y"]), 14, (0, 0, 255), 1)
    cv2.rectangle(t, (0, 0), (400, 26), (0, 0, 0), -1)
    cv2.putText(t, f"{half}  {r['time_s']:.2f}s  {r['offset_px']:.1f}px", (6, 19), 0, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return t


def crops(path, wanted):
    """Đọc video tuần tự, trả về (số khung, {tên nửa: ảnh}) cho các khung cần."""
    cap = cv2.VideoCapture(str(path))
    i = -1
    while cap.grab():
        i += 1
        if wanted(i):
            ok, f = cap.retrieve()
            if ok:
                w = f.shape[1]
                yield i, ({"left": f[:, :w // 2], "right": f[:, w // 2:]} if w > 2 * f.shape[0] else {"whole": f})


def run(path, every, limit, out):
    fps = cv2.VideoCapture(str(path)).get(cv2.CAP_PROP_FPS) or 25
    rows, ells = [], {}
    for i, halves in crops(path, lambda i: i % every == 0):
        for h, x in halves.items():
            r, ells[i, h] = measure(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), limit)
            r.update(frame=i, time_s=round(i / fps, 3), half=h)
            rows.append(r)
    for h in {r["half"] for r in rows}:
        drop_size_jumps([r for r in rows if r["half"] == h])
    worst = {}                            # mỗi giây chỉ giữ khung lệch nhất để hình không lặp
    for r in rows:
        k = (r["half"], int(r["time_s"]))
        if r["status"] == "off" and (k not in worst or worst[k]["offset_px"] < r["offset_px"]):
            worst[k] = r
    if not rows:
        return [dict(video=path.name, half="-", error="không đọc được")]
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"{path.stem}_marker.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, COLS)
        wr.writeheader()
        wr.writerows(rows)
    png = out / f"{path.stem}_marker.png"
    png.unlink(missing_ok=True)
    if worst:
        pick = sorted(worst.values(), key=lambda r: -r["offset_px"])[:9]
        need = {r["frame"] for r in pick}
        img = dict(crops(path, need.__contains__))
        top = [draw(img[r["frame"]][r["half"]], r, ells[r["frame"], r["half"]], r["half"]) for r in pick]
        top += [np.zeros_like(top[0])] * (-len(top) % 3)
        sheet = np.vstack([np.hstack(top[k:k + 3]) for k in range(0, len(top), 3)])
        png.write_bytes(cv2.imencode(".png", sheet)[1].tobytes())
    res = []
    for h in dict.fromkeys(r["half"] for r in rows):
        R = [r for r in rows if r["half"] == h]
        n = {s: sum(r["status"] == s for r in R) for s in ("ok", "off", "unsure", "no_marker", "no_pupil")}
        d = [r["offset_px"] for r in R if r["status"] in ("ok", "off")]
        res.append(dict(video=path.name, half=h, frames=len(R), **n,
                        off_percent=round(100 * n["off"] / len(d), 1) if d else "",
                        median_px=round(float(np.median(d)), 2) if d else "",
                        p95_px=round(float(np.percentile(d, 95)), 2) if d else ""))
    return res


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", type=Path, nargs="+", help="video hoặc thư mục")
    p.add_argument("--limit", type=float, default=4, help="lệch quá bao nhiêu pixel thì báo (mặc định 4)")
    p.add_argument("--every", type=int, default=5, help="chỉ lấy 1 trong N khung hình (mặc định 5)")
    p.add_argument("--out", type=Path, help="thư mục kết quả (mặc định: cạnh video)")
    a = p.parse_args()
    if a.every < 1 or a.limit <= 0:
        p.error("--every phải từ 1 trở lên và --limit phải dương")
    vids = []
    for v in a.video:
        if v.is_dir():                    # bỏ camera phòng và video phủ do run.py tạo
            vids += sorted(f for f in v.glob("*.mp4") if not f.stem.endswith(("_Room", "_deepvog")))
        elif v.is_file():
            vids.append(v)
        else:
            p.error(f"không thấy: {v}")
    if not vids:
        p.error("không có video .mp4 nào")
    with ProcessPoolExecutor(max_workers=4) as ex:
        jobs = [ex.submit(run, v, a.every, a.limit, a.out or v.parent) for v in vids]
        res = []
        for v, j in zip(vids, jobs):
            try:
                res += j.result()
            except Exception as err:      # một video hỏng không làm dừng cả thư mục
                res.append(dict(video=v.name, half="-", error=repr(err)))
    res.sort(key=lambda r: -(r.get("off_percent") or 0))
    print(f"Ngưỡng báo lệch: {a.limit:g} px\n")
    print(f"{'lệch %':>7} {'giữa':>6} {'p95':>6} {'đo được':>8} {'không chắc':>11} {'mất +':>6} {'không mắt':>10}  video")
    for r in res:
        if "error" in r:
            print(f"   lỗi: {r['video']}: {r['error']}")
            continue
        print(f"{r['off_percent']:>7} {r['median_px']:>6} {r['p95_px']:>6} {r['ok'] + r['off']:>8} {r['unsure']:>11} "
              f"{r['no_marker']:>6} {r['no_pupil']:>10}  {r['video']} [{r['half']}]")
    if len(vids) > 1:
        f = (a.out or vids[0].parent) / "Tong hop_marker.csv"
        with open(f, "w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, ["video", "half", "frames", "ok", "off", "unsure", "no_marker", "no_pupil",
                                     "off_percent", "median_px", "p95_px", "error"])
            wr.writeheader()
            wr.writerows(res)
        print(f"\nBảng xếp hạng: {f}")


if __name__ == "__main__":
    sys.exit(main())
