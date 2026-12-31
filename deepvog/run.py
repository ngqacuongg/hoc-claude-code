# /// script
# requires-python = "==3.11.*"
# dependencies = [
#   "tensorflow==2.15.1",
#   "tensorflow-metal==1.1.0; sys_platform == 'darwin' and platform_machine == 'arm64'",
#   "numpy<2", "scikit-image", "matplotlib", "pillow", "imageio-ffmpeg",
# ]
# ///
"""Chạy DeepVOG trên một video mắt, xuất CSV và video phủ.

  uv run deepvog/run.py "mat.mp4" --flen 6 --sensor 3.6,4.8

Mã gốc: https://github.com/pydsgz/DeepVOG (GPL-3.0), tải về ~/.cache ở lần chạy đầu.
"""
import argparse, csv, json, subprocess, sys, time, types
from pathlib import Path

COMMIT = "2b8644c"
SRC = Path.home() / ".cache" / f"deepvog-{COMMIT}"
MIN_CONF = 0.96  # ngưỡng tác giả khuyên dùng


def args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", type=Path, help="video chỉ quay một mắt")
    p.add_argument("--fit", type=Path, help="video riêng để khớp nhãn cầu (người được đo đảo mắt ra các phía)")
    p.add_argument("--model", type=Path, help="dùng lại nhãn cầu đã khớp (file _deepvog.json)")
    p.add_argument("--flen", type=float, help="tiêu cự camera, mm (mặc định 6)")
    p.add_argument("--sensor", help="cỡ cảm biến cao,rộng, mm (mặc định 3.6,4.8)")
    p.add_argument("--half", choices=["left", "right"], help="video ghép hai mắt cạnh nhau: chỉ lấy nửa trái/phải của ẢNH")
    p.add_argument("--every", type=int, default=1, help="chỉ lấy 1 trong N khung hình")
    p.add_argument("--out", type=Path, help="thư mục kết quả (mặc định: cạnh video)")
    p.add_argument("--original-fit", action="store_true", help="khớp nhãn cầu y như mã gốc (kém ổn định hơn)")
    a = p.parse_args()
    if a.fit and a.model:
        p.error("chỉ dùng một trong hai: --fit hoặc --model")
    if a.every < 1:
        p.error("--every phải từ 1 trở lên")
    for f in (a.video, a.fit, a.model):
        if f and not f.is_file():
            p.error(f"không thấy file: {f}")
    a.default_cam = a.flen is None or a.sensor is None
    a.flen = 6.0 if a.flen is None else a.flen
    try:
        a.sensor = [float(x) for x in (a.sensor or "3.6,4.8").split(",")]
        assert len(a.sensor) == 2 and min(a.sensor + [a.flen]) > 0
    except (ValueError, AssertionError):
        p.error("--sensor cần dạng cao,rộng, ví dụ 3.6,4.8; mọi số phải dương")
    return a


def load_deepvog():
    """Tải mã gốc đúng một commit, rồi vá hai chỗ hỏng với thư viện mới."""
    if not (SRC / "ready").exists():
        print("Tải DeepVOG lần đầu (khoảng 100 MB)...", flush=True)
        for c in (["init", "-q", str(SRC)],
                  ["-C", str(SRC), "fetch", "-q", "https://github.com/pydsgz/DeepVOG.git", "master"],
                  ["-C", str(SRC), "checkout", "-q", "-f", COMMIT]):
            subprocess.run(["git", *c], check=True)
        for f, old, new in (("model/DeepVOG_model.py", "if X_jump == 0:", "if isinstance(X_jump, int):"),
                            ("eyefitter.py", ".astype(np.int)", ".astype(int)")):
            path = SRC / "deepvog" / f
            s = path.read_text()
            if s.count(old) != 1:
                sys.exit(f"Mã gốc khác dự kiến, không vá được {f}")
            path.write_text(s.replace(old, new))
        (SRC / "ready").touch()
    # DeepVOG chỉ dùng skvideo để đọc video; ở đây ffmpeg làm việc đó
    for n in ("skvideo", "skvideo.io"):
        sys.modules[n] = types.ModuleType(n)
    sys.modules["skvideo"].io = sys.modules["skvideo.io"]
    sys.path.insert(0, str(SRC))


def frames(path, every, half=None):
    import imageio_ffmpeg, numpy as np
    g = imageio_ffmpeg.read_frames(str(path))
    meta = next(g)
    w, h = meta["size"]
    x0, x1 = {None: (0, w), "left": (0, w // 2), "right": (w - w // 2, w)}[half]
    yield {**meta, "size": (x1 - x0, h)}
    for i, b in enumerate(g):
        if i % every == 0:
            yield i, np.frombuffer(b, np.uint8).reshape(h, w, 3)[:, x0:x1]


def observe(path, every, net, fitter, half=None):
    """Tách đồng tử và khớp elip cho từng khung; giữ lại hai lời giải để tính góc sau."""
    import numpy as np
    from deepvog.inferer import gaze_inferer
    g = frames(path, every, half)
    meta = next(g)
    w, h = meta["size"]
    if abs(w / h - 4 / 3) > 0.02:
        print(f"Chú ý: video {w}x{h} không phải tỉ lệ 4:3. DeepVOG sẽ bóp méo ảnh nên góc sẽ sai; hãy cắt về 4:3" + (", hoặc thêm --half left/right nếu video ghép hai mắt." if w / h > 2 else "."))
    total = max(1, round(meta["duration"] * meta["fps"] / every))
    obs, batch, t0 = [], [], time.time()

    def flush():
        P = net.predict(np.stack([x for _, x in batch]), verbose=0)[..., 1]
        for (i, _), p in zip(batch, P):
            *sol, e = fitter.unproject_single_observation(p)
            obs.append(dict(i=i, sol=sol, ell=e[2:6], conf=float(e[6]), centre=fitter.current_ellipse_centre))
        batch.clear()
        s = (time.time() - t0) / len(obs) * max(0, total - len(obs))
        print(f"\r{path.name}: {len(obs)}/{total} khung, còn khoảng {s:.0f} giây   ", end="", flush=True)

    for i, f in g:
        batch.append((i, gaze_inferer._preprocess_image(f, (h, w) == (240, 320)).astype("float32")))
        if len(batch) == 16:
            flush()
    if batch:
        flush()
    print()
    if not obs:
        sys.exit("Không đọc được khung hình nào.")
    return meta, obs


def restore(fitter, o):
    (fitter.current_gaze_pos, fitter.current_gaze_neg,
     fitter.current_pupil_3Dcentre_pos, fitter.current_pupil_3Dcentre_neg) = o["sol"]
    fitter.current_ellipse_centre = o["centre"]


def fit_eye(fitter, obs, original=False):
    import numpy as np
    import deepvog.eyefitter as ef
    from deepvog.intersection import fit_ransac
    # Mã gốc chấm điểm RANSAC bằng vectơ chưa chuẩn hoá, nên tâm mắt nhảy theo mẫu ngẫu nhiên
    ef.fit_ransac = fit_ransac if original else (
        lambda a, n, **k: fit_ransac(a, n / np.linalg.norm(n, axis=1, keepdims=True), **k))
    good = [o for o in obs if o["centre"] is not None and o["conf"] > MIN_CONF]
    if len(good) < 10:
        sys.exit(f"Chỉ có {len(good)} khung đủ tin cậy, không khớp được nhãn cầu. Kiểm tra video chỉ có một mắt và đủ nét.")
    for o in good:
        restore(fitter, o)
        fitter.add_to_fitting()
    np.random.seed(0)  # RANSAC lấy mẫu ngẫu nhiên: cố định để chạy lại ra cùng kết quả
    # Mã gốc đặt ngưỡng 10 x số khung nên video ngắn dễ hỏng; ở đây có mức sàn
    try:
        fitter.fit_projected_eye_centre(ransac=True, max_iters=100, min_distance=max(10 * len(obs), 10000))
        fitter.estimate_eye_sphere()
    except (TypeError, np.linalg.LinAlgError):
        sys.exit("Không khớp được nhãn cầu. Thử --fit với video đảo mắt ra các phía.")
    ratio = [min(o["ell"][1:3]) / max(o["ell"][1:3]) for o in good]
    if np.mean(np.array(ratio) < 0.9) < 0.1:
        print("Chú ý: đồng tử hầu như luôn tròn, nên tâm nhãn cầu kém chắc. Nên dùng --fit với video đảo mắt.")


def gaze(fitter, obs, fps):
    import numpy as np
    from deepvog.utils import convert_vec2angle31
    rows = []
    for o in obs:
        r = dict(frame=o["i"], time_s=round(o["i"] / fps, 4))
        if o["centre"] is not None:
            restore(fitter, o)
            _, n, _, ok = fitter.gen_consistent_pupil()
            x, y = convert_vec2angle31(n[0])
            c, w, h, _ = o["ell"]
            ratio = min(w, h) / max(w, h)
            if np.all(np.isfinite([x, y, ratio])):
                r.update(pupil2D_x=round(c[0], 3), pupil2D_y=round(c[1], 3), gaze_x=round(x, 3), gaze_y=round(y, 3),
                         confidence=round(o["conf"], 4), consistence=int(ok), yaw_deg=round(90 - x, 3),
                         pitch_deg=round(90 - y, 3), axis_ratio=round(ratio, 3))
        r["keep"] = int(r.get("confidence", 0) > MIN_CONF and r.get("consistence", 0) == 1)
        rows.append(r)
    return rows


COLS = ["frame", "time_s", "pupil2D_x", "pupil2D_y", "gaze_x", "gaze_y", "confidence", "consistence",
        "yaw_deg", "pitch_deg", "axis_ratio", "keep"]


def overlay(path, every, meta, obs, rows, eye2d, out, half=None):
    """Vẽ elip, trục mắt và góc lên video; cam là khung nên bỏ."""
    import imageio_ffmpeg, numpy as np
    from PIL import Image, ImageDraw, ImageFont
    W, H = meta["size"]
    k = max(1, 640 / W)
    size = (round(W * k / 2) * 2, round(H * k / 2) * 2)
    sx, sy = size[0] / 320, size[1] / 240
    font = ImageFont.load_default(size=max(14, size[1] // 26))
    wr = imageio_ffmpeg.write_frames(str(out), size, fps=meta["fps"] / every, codec="libx264", quality=7, macro_block_size=2)
    wr.send(None)
    g = frames(path, every, half)
    next(g)
    t = np.linspace(0, 2 * np.pi, 80)
    for (i, f), o, r in zip(g, obs, rows):
        im = Image.fromarray(np.ascontiguousarray(f)).resize(size)
        d = ImageDraw.Draw(im)
        text = "no pupil"
        if "yaw_deg" in r:
            c, w, h, a = o["ell"]
            col = "#ffd27d" if r["keep"] else "#ff7a4d"
            x = c[0] + w * np.cos(t) * np.cos(a) - h * np.sin(t) * np.sin(a)
            y = c[1] + w * np.cos(t) * np.sin(a) + h * np.sin(t) * np.cos(a)
            d.line(list(zip(x * sx, y * sy)), fill=col, width=3)
            d.line([(eye2d[0] * sx, eye2d[1] * sy), (c[0] * sx, c[1] * sy)], fill="#7fd0f7", width=3)
            text = f"yaw {r['yaw_deg']:+.1f}  pitch {r['pitch_deg']:+.1f}  conf {r['confidence']:.2f}" + ("" if r["keep"] else "  DROP")
        text = f"{r['time_s']:.2f}s  " + text
        d.rectangle([0, 0, d.textlength(text, font=font) + 16, font.size + 12], fill="#1c1e20")
        d.text((8, 4), text, font=font, fill="#ffffff")
        wr.send(im.tobytes())
    wr.close()


def main():
    a = args()
    if a.default_cam:
        print("Chú ý: đang dùng thông số camera mặc định cho phần bạn chưa nhập (6 mm; 3.6x4.8 mm). Sai tiêu cự thì góc sẽ sai.")
    load_deepvog()
    import numpy as np
    from deepvog.eyefitter import SingleEyeFitter
    from deepvog.model.DeepVOG_model import load_DeepVOG
    # Ảnh luôn được đưa về 240x320, nên chỉ cần tỉ lệ điểm ảnh trên mm của khung đó
    px = float(np.hypot(240, 320) / np.hypot(*a.sensor))
    fitter = SingleEyeFitter(a.flen * px, 2 * px, 50 * px)
    net = load_DeepVOG()
    cam = dict(flen=a.flen, sensor=a.sensor)

    if a.model:
        m = json.loads(a.model.read_text())
        if m.get("camera", cam) != cam:
            sys.exit(f"Nhãn cầu này khớp với camera khác: {m['camera']}. Nhập lại --flen và --sensor cho giống.")
        fitter.eye_centre, fitter.aver_eye_radius = np.array(m["eye_centre"]), m["aver_eye_radius"]
    if a.fit:
        fit_eye(fitter, observe(a.fit, a.every, net, fitter, a.half)[1], a.original_fit)
    meta, obs = observe(a.video, a.every, net, fitter, a.half)
    if not (a.model or a.fit):
        fit_eye(fitter, obs, a.original_fit)

    rows = gaze(fitter, obs, meta["fps"])
    out = a.out or a.video.resolve().parent
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"{a.video.stem}{'_' + a.half if a.half else ''}_deepvog"
    with open(f"{stem}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows)
    if not a.model:
        Path(f"{stem}.json").write_text(json.dumps(dict(
            eye_centre=fitter.eye_centre.tolist(), aver_eye_radius=float(fitter.aver_eye_radius), camera=cam), indent=1))
    C = fitter.eye_centre.ravel()
    eye2d = fitter.focal_length * C[:2] / C[2] + np.array([160, 120])
    print("Vẽ video phủ...", flush=True)
    overlay(a.video, a.every, meta, obs, rows, eye2d, f"{stem}.mp4", a.half)

    keep = [r for r in rows if r["keep"]]
    print(f"Giữ được {len(keep)}/{len(rows)} khung ({100 * len(keep) / len(rows):.0f}%).")
    for k, n in (("yaw_deg", "Ngang"), ("pitch_deg", "Dọc")):
        if keep:
            v = [r[k] for r in keep]
            print(f"{n}: {min(v):.1f} đến {max(v):.1f} độ")
    print("Kết quả:", *(f"  {p}" for p in sorted(out.glob(f"{stem.name}.*"))), sep="\n")


if __name__ == "__main__":
    main()
