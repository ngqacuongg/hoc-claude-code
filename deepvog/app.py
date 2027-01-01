"""Trang kéo thả video mắt: máy tự đo rồi vẽ kết quả. Chạy hoàn toàn trên máy này, không gửi gì ra mạng.

Chạy:  ~/.cache/3deepvog/venv/bin/python deepvog/app.py --data "<thư mục lưu video và kết quả>"

Mỗi video có một thư mục riêng trong --data: bản sao video, kết quả của trace.py, trace3d.py, aspv.py và bảng mốc nằm/ngồi.
App chỉ gọi ba script đó nên số liệu giống hệt khi chạy bằng lệnh. Chỉ đo, không chẩn đoán; đơn vị pixel, chưa phải độ.
Trang chỉ mở được từ chính máy này (127.0.0.1) và cần cookie do app cấp, nên trang web khác không đọc được video.
Tắt app: đóng cửa sổ Terminal hoặc bấm Control + C. Video đang đo dở sẽ được đo tiếp ở lần mở sau.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
NAME = "Video goc"                       # aspv.py chỉ đọc tên file có dấu cách
MAX_BYTES = 2 * 1024 ** 3
MIN_SECONDS = 5
KEY = secrets.token_urlsafe(24)
LOCK = threading.RLock()
WAKE = threading.Event()
RUNNING = {}                             # id -> tiến trình con đang chạy
PHASES = ("lying_start", "lying_end", "sitting_start")


class Bad(Exception):
    """Lỗi do dữ liệu người dùng đưa vào; câu báo hiện nguyên văn trên trang."""


def save(path, text):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(path)


def info(job, **new):
    with LOCK:
        f = job / "info.json"
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        if new:
            d.update(new)
            save(f, json.dumps(d, ensure_ascii=False, indent=1))
        return d


def jobs():
    return sorted((f.parent for f in DATA.glob("*/info.json") if not f.parent.name.startswith(".")), reverse=True)


def find(name):
    for j in jobs():
        if j.name == name:
            return j
    raise Bad("Không tìm thấy video này. Thư mục của nó có thể đã bị xoá hoặc đổi tên.")


def probe(path):
    """Chỉ nhận video có hai mắt cạnh nhau, vì nhịp nào cũng cần mắt kia xác nhận."""
    import cv2
    cap = cv2.VideoCapture(str(path))
    w, h, n, fps = (cap.get(k) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FRAME_COUNT, cv2.CAP_PROP_FPS))
    ok = cap.read()[0]
    cap.release()
    if not ok or not fps or n < 1:
        raise Bad("Không đọc được file này như một video. Hãy thử mở nó bằng QuickTime, hoặc xuất lại sang .mp4.")
    if w <= 2 * h:
        raise Bad(f"Khung hình {w:.0f} × {h:.0f} không phải hai mắt cạnh nhau. App cần video kiểu VisualEyes, ví dụ 640 × 240.")
    if n / fps < MIN_SECONDS:
        raise Bad(f"Video chỉ dài {n / fps:.1f} giây. aSPV cần ít nhất {MIN_SECONDS} giây.")
    return dict(width=int(w), height=int(h), seconds=round(n / fps, 2), fps=round(fps, 3))


def add(stream, size, title):
    """Chép video vào thư mục riêng. Video đã có (giống hệt từng byte) thì trả về bản cũ."""
    title = re.sub(r"[\x00-\x1f/:\\]", " ", title).strip() or "Video"
    tmp = Path(tempfile.mkdtemp(prefix=".tai-len-", dir=DATA))
    try:
        video, sha, left = tmp / f"{NAME}.mp4", hashlib.sha256(), size
        with open(video, "wb") as fh:
            while left:
                part = stream.read(min(left, 1 << 20))
                if not part:
                    raise Bad("Việc chép video bị ngắt giữa chừng. Hãy thả lại file.")
                fh.write(part)
                sha.update(part)
                left -= len(part)
        video.chmod(0o600)
        with LOCK:
            for j in jobs():
                if info(j).get("sha256") == sha.hexdigest():
                    return j, True
        facts = probe(video)
        with LOCK:
            stem = f"{time.strftime('%Y-%m-%d %H-%M-%S')} {Path(title).stem[:80].strip()}"
            job, k = DATA / stem, 2
            while job.exists():
                job, k = DATA / f"{stem} ({k})", k + 1
            info(tmp, title=title, sha256=sha.hexdigest(), state="waiting", added=time.strftime("%Y-%m-%d %H:%M"), **facts)
            tmp.rename(job)
        WAKE.set()
        return job, False
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)


def script(job, name, *args):
    """Chạy một script đo, giữ nhật ký trong thư mục của video."""
    log = job / f"{Path(name).stem}.log"
    with open(log, "w", encoding="utf-8") as fh:
        p = subprocess.Popen([sys.executable, str(HERE / name), *map(str, args)], stdout=fh, stderr=subprocess.STDOUT,
                             start_new_session=True)      # nhóm riêng, để tắt app thì tắt được cả tiến trình cháu
        RUNNING[job.name] = p
        code = p.wait()
        RUNNING.pop(job.name, None)
    text = log.read_text(encoding="utf-8", errors="replace")
    if code or "LỖI" in text:
        last = next((x for x in reversed(text.splitlines()) if "LỖI" in x or x.strip()), "")
        raise RuntimeError(f"{name}: {last.strip()[-300:]}")


def beats(job, marks=None):
    """Tính aSPV vào thư mục tạm rồi mới thay, để trang không đọc phải bảng dở."""
    name = "aSPV nam ngoi" if marks else "aSPV"
    with tempfile.TemporaryDirectory(dir=job) as tmp:
        out, extra = Path(tmp) / name, []
        if marks:
            f = Path(tmp) / "moc.csv"
            f.write_text("video," + ",".join(PHASES) + f"\n{NAME}," + ",".join(str(marks[k]) for k in PHASES) + "\n", encoding="utf-8")
            extra = ["--phases", f]
        script(job, "aspv.py", job / "3DeepVOG", "--out", out, *extra)
        with LOCK:
            shutil.rmtree(job / name, ignore_errors=True)
            out.rename(job / name)


def work():
    while True:
        todo = [j for j in reversed(jobs()) if info(j)["state"] in ("waiting", "running")]
        if not todo:
            WAKE.wait()
            WAKE.clear()
            continue
        job, t = todo[0], time.time()
        try:
            info(job, state="running", step=1)
            script(job, "trace.py", job, "--out", job / "So bo")
            if not (job / "So bo" / f"{NAME}_trace.csv").exists():
                raise RuntimeError("trace.py không ra kết quả")
            info(job, step=2)
            script(job, "trace3d.py", job, "--base", job / "So bo", "--out", job / "3DeepVOG")
            info(job, step=3)
            beats(job)
            info(job, state="done", took=round(time.time() - t))
        except Exception as err:
            if job.exists():
                info(job, state="error", error=str(err))
            print(f"{job.name}: {err}", file=sys.stderr)


def progress(job, d):
    """Phần trăm của cả quá trình, đọc từ nhật ký. Bước 1 chiếm khoảng một phần tư thời gian."""
    def last(f, pattern):
        got = re.findall(pattern, f.read_text(encoding="utf-8", errors="ignore")) if f.exists() else []
        return min(1, int(got[-1][0]) / max(1, int(got[-1][1]))) if got else 0
    if d["step"] == 1:
        return 24 * last(job / "trace.log", r"khung (\d+)/(\d+)")
    if d["step"] == 2:
        return 24 + 37 * sum(last(job / "3DeepVOG/log" / f"{NAME}_{h}.log", r"(\d+)/(\d+) \[") for h in ("left", "right"))
    return 98


def card(job):
    d = info(job)
    out = {k: d.get(k) for k in ("title", "state", "step", "added", "seconds", "width", "height", "error", "took")}
    return dict(out, id=job.name, percent=round(progress(job, d)) if d["state"] == "running" else None)


def rows(f):
    return list(csv.DictReader(open(f, encoding="utf-8"))) if f.exists() else []


def number(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def table(folder):
    keep = ("tracked_percent", "beats", "aspv_px_s", "begin_s", "beats_in_window", "opposite_beats", "unfiltered_aspv_px_s")
    sums = [dict(half=r["half"], direction=r["direction"], phase=r.get("phase", ""), **{k: number(r[k]) for k in keep})
            for r in rows(folder / "Tong hop_aspv.csv") if r["source"] == "pupil"]
    each = [dict(half=r["half"], direction=r["direction"], phase=r.get("phase", ""), **{k: number(r[k]) for k in ("t_start", "t_fast", "t_end", "spv")})
            for r in rows(folder / "Tung nhip_aspv.csv") if r["source"] == "pupil" and number(r["confirmed"]) == 1]
    return dict(table=sums, beats=each)


def result(job):
    with LOCK:
        d = info(job)
        eyes = {}
        for r in rows(job / "3DeepVOG" / f"{NAME}_trace.csv"):
            e = eyes.setdefault(r["half"], dict(t=[], x=[], y=[], d=[]))
            e["t"].append(number(r["time_s"]))
            for k, c in (("x", "pupil_x"), ("y", "pupil_y"), ("d", "pupil_diameter")):
                e[k].append(number(r[c]) if r["good"] == "1" else None)
        marks = d.get("marks")
        return dict(card(job), eyes=eyes, marks=marks, whole=table(job / "aSPV"), split=table(job / "aSPV nam ngoi") if marks else None)


def set_marks(job, body):
    d = info(job)
    if d["state"] != "done":
        raise Bad("Video chưa đo xong.")
    if body is None:
        info(job, marks=None)
        return
    m = {k: number(body.get(k)) if isinstance(body, dict) else None for k in PHASES}
    a, b, c = m.values()
    if None in (a, b, c) or not 0 <= a < b < c < d["seconds"]:
        raise Bad("Ba mốc phải theo thứ tự: nằm yên, bắt đầu ngồi dậy, ngồi yên.")
    if b - a < MIN_SECONDS or d["seconds"] - c < MIN_SECONDS:
        raise Bad(f"Mỗi tư thế phải dài ít nhất {MIN_SECONDS} giây thì mới tính được aSPV.")
    with MARKING:
        beats(job, m)
        info(job, marks=m)


MARKING = threading.Lock()


class Web(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, code, body, kind="application/json; charset=utf-8", **head):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "no-store",
                     "X-Content-Type-Options": "nosniff", "Cross-Origin-Resource-Policy": "same-origin", **head}.items():
            self.send_header(k.replace("_", "-"), str(v))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def allowed(self, write=False):
        port = self.server.server_port
        if self.headers.get("Host") != f"127.0.0.1:{port}":
            return False
        if write and self.headers.get("Origin") != f"http://127.0.0.1:{port}":
            return False
        got = re.search(rf"(?:^|; )deepvog{port}=([\w-]+)", self.headers.get("Cookie", ""))
        return bool(got) and secrets.compare_digest(got[1], KEY)

    def guard(self, act):
        try:
            act()
        except Bad as err:
            self.reply(400, {"error": str(err)})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as err:
            print(f"{self.path}: {err!r}", file=sys.stderr)
            self.reply(500, {"error": "App gặp lỗi khi xử lý. Chi tiết nằm trong cửa sổ Terminal."})

    def do_GET(self):
        self.guard(self.get)

    def do_POST(self):
        self.close_connection = True      # bị từ chối thì phần thân chưa đọc không lẫn sang yêu cầu sau
        self.guard(self.post)

    def get(self):
        port = self.server.server_port
        path = self.path.split("?")[0]
        if self.headers.get("Host") != f"127.0.0.1:{port}":
            return self.reply(403, {"error": "Chỉ mở được từ máy này."})
        if path == "/ping":
            return self.reply(200, {"app": "deepvog", "data": str(DATA)})
        if path == "/":
            # khoá nằm trong cookie, không nằm trong địa chỉ, nên không lưu lại trong lịch sử trình duyệt
            return self.reply(200, (HERE / "app.html").read_bytes(), "text/html; charset=utf-8",
                              Set_Cookie=f"deepvog{port}={KEY}; HttpOnly; SameSite=Strict; Path=/", X_Frame_Options="DENY")
        if not self.allowed():
            return self.reply(403, {"error": "Phiên này đã cũ. Hãy tải lại trang."})
        kind, _, name = path[1:].partition("/")
        if kind == "list":
            return self.reply(200, [card(j) for j in jobs()])
        if kind == "job":
            return self.reply(200, result(find(unquote(name))))
        if kind == "video":
            return self.video(find(unquote(name)) / f"{NAME}.mp4")
        self.reply(404, {"error": "Không có trang này."})

    def video(self, f):
        """Trả video theo từng khúc; Safari không tua được nếu thiếu phần này."""
        size = f.stat().st_size
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        a, b, code = 0, size - 1, 200
        if m and (m[1] or m[2]):
            a, b = (int(m[1]), min(int(m[2] or size), size - 1)) if m[1] else (max(0, size - int(m[2])), size - 1)
            code = 206
            if a > b:
                return self.reply(416, b"", Content_Range=f"bytes */{size}")
        with open(f, "rb") as fh:
            fh.seek(a)
            b = min(b, a + (4 << 20) - 1) if code == 206 else b
            body = fh.read(b - a + 1)
        head = {"Content_Range": f"bytes {a}-{b}/{size}"} if code == 206 else {}
        self.reply(code, body, "video/mp4", Accept_Ranges="bytes", **head)

    def post(self):
        if not self.allowed(write=True):
            return self.reply(403, {"error": "Phiên này đã cũ. Hãy tải lại trang."})
        kind, _, name = self.path[1:].partition("/")
        size = int(self.headers.get("Content-Length") or 0)
        if kind == "upload":
            if not 0 < size <= MAX_BYTES:
                raise Bad("File trống hoặc lớn hơn 2 GB.")
            job, old = add(self.rfile, size, unquote(self.headers.get("X-Name", "")))
            return self.reply(200, {"id": job.name, "old": old})
        body = json.loads(self.rfile.read(min(size, 10000)) or b"null")
        job = find(unquote(name))
        if kind == "marks":
            set_marks(job, body)
            return self.reply(200, result(job))
        if kind == "retry":
            if info(job)["state"] == "error":
                info(job, state="waiting", error=None)
                WAKE.set()
            return self.reply(200, card(job))
        if kind == "open":
            subprocess.run(["open", str(job)], check=True)
            return self.reply(200, {})
        self.reply(404, {"error": "Không có việc này."})


def main():
    global DATA
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, required=True, help="thư mục lưu video và kết quả; để ngoài repo")
    p.add_argument("--port", type=int, default=8175)
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()
    DATA = a.data.expanduser().resolve()
    if DATA.is_relative_to(HERE.parent):
        p.error("--data phải nằm ngoài repo, vì repo này công khai")
    if not (Path.home() / ".cache/3deepvog/src").exists():
        p.error("chưa cài 3DeepVOG ở ~/.cache/3deepvog (xem trace3d.py)")
    url = f"http://127.0.0.1:{a.port}/"
    try:
        web = ThreadingHTTPServer(("127.0.0.1", a.port), Web)
    except OSError:
        try:                              # bấm mở lần hai: chỉ cần mở lại trang
            same = json.load(urllib.request.urlopen(url + "ping", timeout=3)).get("data") == str(DATA)
        except Exception:
            same = False
        if not same:
            p.error(f"cổng {a.port} đang có chương trình khác dùng; thử --port {a.port + 1}")
        print("App đang chạy sẵn, mở lại trang.")
        return None if a.no_browser else webbrowser.open(url)
    DATA.mkdir(parents=True, exist_ok=True)
    DATA.chmod(0o700)
    for f in DATA.glob(".tai-len-*"):     # bản chép dở của lần mở trước
        shutil.rmtree(f)
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, signal.default_int_handler)
    web.daemon_threads = True
    threading.Thread(target=work, daemon=True).start()
    print(f"App đang chạy ở {url}\nVideo và kết quả lưu ở {DATA}\nĐóng cửa sổ này để tắt app.", flush=True)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for q in list(RUNNING.values()):
            os.killpg(q.pid, signal.SIGTERM)


if __name__ == "__main__":
    main()
