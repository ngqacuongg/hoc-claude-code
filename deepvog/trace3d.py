# /// script
# requires-python = "==3.11.*"
# dependencies = ["torch==2.9.1", "torchvision==0.24.1", "monai==1.5.1", "kornia==0.8.2", "transformers==4.57.5",
#   "vispy==0.16.1", "opencv-python==4.10.0.84", "numpy==1.26.4", "pandas==2.3.3", "scipy==1.17.1",
#   "scikit-image==0.26.0", "scikit-video==1.1.11", "imageio==2.39.0", "matplotlib==3.10.8", "tqdm"]
# ///
"""Đo tâm và cỡ đồng tử bằng 3DeepVOG cho cả thư mục video, thay phần pupil trong kết quả của trace.py.

Chạy:  <python của 3DeepVOG> deepvog/trace3d.py "<thư mục video>" --base "<thư mục _trace.csv của trace.py>" --out "<thư mục kết quả>"

Ra <tên>_trace.csv cùng định dạng với trace.py nên aspv.py đọc được ngay; dấu + (marker_x, marker_y) lấy từ --base.
Chạy lại thì bỏ qua video đã đo. Không đo góc xoáy: phần đó chưa tin được trên loại video này.
Mọi thứ chạy trên máy này; ảnh cắt từng mắt chỉ nằm trong thư mục tạm và bị xoá sau mỗi video.
"""
import argparse
import csv
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path.home() / ".cache/3deepvog"
SRC = ROOT / "src"                       # https://github.com/DSGZ-MotionLab/3DeepVOG, commit 13e07a3
MIN_CONFIDENCE = 0.96                    # độ tin của viền đồng tử, theo thử nghiệm trên 8 video
HALVES = ("left", "right")


def worker(clip, out):
    """Một mắt, một tiến trình riêng: mắt này lỗi thì các mắt khác vẫn chạy tiếp."""
    from unittest.mock import MagicMock
    # pye3d chỉ cần cho hướng nhìn theo độ và không cài được trên máy này
    for m in ("", ".detector_3d", ".geometry", ".geometry.primitives", ".geometry.projections", ".observation"):
        sys.modules["pye3d" + m] = MagicMock()
    sys.modules["pye3d.observation"].Observation = type("Observation", (), {})
    sys.path.insert(0, str(SRC))
    import torch
    torch.cuda.synchronize = lambda *a, **k: None
    torch.manual_seed(0)
    from threedeepvog.main import run_3deepvog
    sys.argv = sys.argv[:1]              # gói này tự đọc sys.argv
    run_3deepvog({
        "pred_vid": clip, "log_dir": out, "device": "mps" if torch.backends.mps.is_available() else "cpu",
        "segmentation_model": "SegResNet_3in3out", "connected_components": "morph", "is_parallel": True,
        "model_frozen": True, "gaze_tracking_flag": False, "torsion_tracking_flag": False, "seg_video_flag": False,
        "fit_video_flag": False, "write_seg_video_type": "processed", "eyeball_path": None, "mode": "predict",
        "focal_length": 16.0, "sensor_size": (4.8, 3.6)})


def split(video, folder):
    """Cắt hai mắt ra hai file không nén mất dữ liệu; trả về số khung."""
    import cv2
    cap = cv2.VideoCapture(str(video))
    fps, w, h = cap.get(cv2.CAP_PROP_FPS) or 25, int(cap.get(3)), int(cap.get(4))
    if w <= 2 * h:
        raise ValueError(f"khung {w}x{h} không phải hai mắt cạnh nhau")
    outs = [cv2.VideoWriter(f"{folder}/{x}.avi", cv2.VideoWriter_fourcc(*"FFV1"), fps, (w // 2, h)) for x in HALVES]
    n = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        outs[0].write(g[:, :w // 2])
        outs[1].write(g[:, w // 2:])
        n += 1
    for o in outs:
        o.release()
    return n


def measure(video, base, out, timeout):
    import pandas as pd
    rows = list(csv.DictReader(open(base, encoding="utf-8")))
    new, notes = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        n = split(video, tmp)
        env = dict(os.environ, PYTORCH_ENABLE_MPS_FALLBACK="1", HF_HUB_OFFLINE="1")
        for half in HALVES:
            log = out / "log" / f"{video.stem}_{half}.log"
            with open(log, "w") as fh:
                code = subprocess.run([sys.executable, __file__, "--worker", f"{tmp}/{half}.avi", f"{tmp}/{half}"],
                                      stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=tmp, timeout=timeout).returncode
            text = log.read_text(errors="ignore")
            if "Impacting Interactivity" in text or "kIOGPUCommandBuffer" in text:
                raise RuntimeError(f"macOS ngắt việc của GPU, xem {log.name}")   # số liệu có thể sai mà không báo
            f = Path(tmp, half, "predict", "ellipses.pkl")
            if code or not f.exists():
                raise RuntimeError(f"mắt {half} lỗi (mã {code}), xem {log.name}")
            e = pd.read_pickle(f)
            r = pd.read_csv(f.with_name("results.csv"))
            if not len(e) == len(r) == n:
                raise RuntimeError(f"mắt {half}: {len(e)} dòng cho {n} khung")
            good = ((r["valid"] == 1) & (e["pupil_confidence"] > MIN_CONFIDENCE)).to_numpy()
            # pupil_w và pupil_h trong ellipses.pkl là nửa trục
            size = 2 * (e["pupil_w"].to_numpy(float) * e["pupil_h"].to_numpy(float)) ** 0.5
            x, y = e["pupil_center_x"].to_numpy(float), e["pupil_center_y"].to_numpy(float)
            for i in range(n):
                ok = good[i] and x[i] == x[i] and y[i] == y[i]
                new[i, half] = dict(good=int(ok), pupil_x=round(x[i], 3) if ok else "", pupil_y=round(y[i], 3) if ok else "",
                                    pupil_diameter=round(size[i], 3) if ok else "")
            notes.append(f"{100 * good.mean():3.0f}%")
    if {(int(r["frame"]), r["half"]) for r in rows} != set(new):
        raise RuntimeError(f"số khung không khớp với {base.name}")
    for r in rows:                       # support và wobble là của trace.py, không áp dụng ở đây
        r.update(new[int(r["frame"]), r["half"]], support="", wobble="")
    f = out / base.name
    tmp = f.with_suffix(".tmp")          # ghi xong mới đổi tên, để file dở không bị coi là đã đo
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, rows[0])
        w.writeheader()
        w.writerows(rows)
    tmp.chmod(0o600)
    tmp.rename(f)
    return " ".join(notes)


def main():
    if sys.argv[1:2] == ["--worker"]:
        return worker(*sys.argv[2:4])
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path)
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--match", default="", help="chỉ chạy file có chữ này trong tên")
    p.add_argument("--timeout", type=int, default=1800, help="giây tối đa cho một mắt")
    a = p.parse_args()
    if not SRC.exists():
        p.error(f"chưa có mã 3DeepVOG ở {SRC}")
    (a.out / "log").mkdir(parents=True, exist_ok=True)
    a.out.chmod(0o700)
    vids = [v for v in a.folder.glob("*.mp4") if a.match in v.name and not (a.out / f"{v.stem}_trace.csv").exists()]
    vids.sort(key=lambda v: ("Hallpike" not in v.name, v.name))
    print(f"{len(vids)} video cần đo (tin được: mắt trái ảnh, mắt phải ảnh)", flush=True)
    bad = 0
    for k, v in enumerate(vids, 1):
        t = time.time()
        try:
            text = measure(v, a.base / f"{v.stem}_trace.csv", a.out, a.timeout)
        except Exception as err:
            bad += 1
            text = f"LỖI {err}"
        print(f"{k:3}/{len(vids)}  {time.time() - t:4.0f}s  {text}  {v.name}", flush=True)
    print(f"Xong, {bad} lỗi", flush=True)
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
