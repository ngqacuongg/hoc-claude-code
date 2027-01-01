# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Mục đích thư mục

`[hoc-claude-code]` là thư mục **thực hành để học Claude Code**. Mỗi dự án nhỏ nằm trong một thư mục con riêng.

- Repo công khai: https://github.com/ngqacuongg/hoc-claude-code (remote `origin`, nhánh `main`).
- GitHub Pages lấy từ thư mục gốc của nhánh `main`: mọi file đẩy lên đều được đăng công khai tại https://ngqacuongg.github.io/hoc-claude-code/
- `gh` được cài ở `~/.local/bin/gh`. Shell không tương tác của Claude có thể không có thư mục này trong PATH, nên cần gọi bằng đường dẫn đầy đủ.

## Dự án

### `todo/`: todo-list hằng ngày
- Một file `index.html` duy nhất (HTML + CSS + JS thuần), không có build hay thư viện ngoài.
- Chạy bằng lệnh `open todo/index.html` (mở bằng trình duyệt mặc định). Bản trên web: https://ngqacuongg.github.io/hoc-claude-code/todo/
- Dữ liệu lưu trong `localStorage`, khoá `daily-todo-v1`, dạng `{ "YYYY-MM-DD": [{id, text, done}] }`. Khoá ngày theo giờ địa phương (hàm `keyOf`), không dùng UTC.
- Giao diện sáng/tối/tự động lưu ở khoá riêng `daily-todo-theme`, áp dụng qua thuộc tính `data-theme` trên `<html>`.
- Nút Xuất/Nhập ở cuối trang: xuất ra file JSON cùng định dạng trên; nhập thì gộp vào dữ liệu hiện có và bỏ qua việc trùng `id`.
- Xoá một việc thì hiện nút "Hoàn tác" trong 8 giây (`showUndo`), trả việc về đúng ngày và vị trí cũ; vùng chứa có `aria-live` để trình đọc màn hình báo.
- Khi xem ngày hôm nay, `lastUnfinished()` tìm ngày gần nhất còn việc chưa xong để gợi ý chuyển sang hôm nay.
- Trong Browser pane của app, trang chạy dưới dạng `data:` URL nên `localStorage` bị chặn và dữ liệu không được lưu. Muốn kiểm tra tính năng lưu thì phải mở bằng trình duyệt thật.

### `pomodoro/`: Đồng hồ Pomodoro 25/5 phút, đếm số phiên trong ngày
- Một file `index.html` duy nhất, cùng bảng màu với `todo/`. Chạy bằng `open pomodoro/index.html`. Bản trên web: https://ngqacuongg.github.io/hoc-claude-code/pomodoro/
- Dữ liệu lưu trong `localStorage`, khoá `pomodoro-v1`, dạng `{ "YYYY-MM-DD": số phiên tập trung đã xong }`.
- Thời gian còn lại tính từ mốc kết thúc `endAt`, không trừ dần mỗi giây, vì trình duyệt làm chậm `setInterval` khi tab bị ẩn.

### `instagram/`: xem follower, following, ai đã unfollow, ai không follow lại
- Một file `index.html` duy nhất. Chạy bằng `open instagram/index.html`. Bản trên web (sau khi push): https://ngqacuongg.github.io/hoc-claude-code/instagram/
- Bảng màu riêng "Hồng đất" (nền `#fbf4f2`, nhấn `#9c3f50`), người dùng chọn để không trùng màu portfolio; không đổi về bảng màu của `todo/`. Màu nhấn chỉ dùng cho nút chính và mục đang chọn; không dùng ô thống kê đóng khung.
- Đọc file ZIP, JSON hoặc cả thư mục (kéo thả) mà người dùng tự xuất từ Instagram (Trung tâm tài khoản), không đăng nhập hay quét Instagram. Thẻ CSP trong trang chặn mọi kết nối mạng, nên đừng thêm `fetch`, font hay ảnh từ ngoài.
- Dữ liệu lưu trong `localStorage`, khoá `instagram-v1`, dạng `{ snapshots: [{ at, followers: {username: giây}, following: {username: giây}, extra, names }] }`. `extra` (pending, requested, unfollowed, restricted, hidden) và `names` (họ tên) lấy từ các file phụ, có thể thiếu. "Đã unfollow" là phần chênh giữa bản mới nhất và một bản cũ hơn, nên cần ít nhất hai bản.
- Xuất với khoảng ngày mặc định thì `followers_1.json` chỉ có một năm gần nhất, còn `following.json` vẫn đủ. Hàm `since()` nhận ra việc này; mọi phép so sánh phải bỏ những người nằm ngoài khoảng đó, nếu không sẽ báo nhầm hàng trăm người. Khi file thiếu như vậy, mục "Không follow lại bạn" hiện `?` và không kết luận cho bất kỳ ai, vì người vắng mặt có thể đã follow từ trước khoảng đó.
- File phụ dùng cấu trúc `label_values`, nhãn theo ngôn ngữ tài khoản và chữ có dấu bị sai mã (`fixText` sửa). File chỉ có một người là một object, không phải mảng.
- Người biến mất và người mới có cùng thời điểm follow thì coi là đổi username (`compare`).
- File xuất chứa danh sách người thật: không commit. `.gitignore` đã chặn `*.zip` và `instagram/**/*.json`.

### `science-cv/`: công cụ làm CV khoa học, in ra PDF
- Một file `index.html` duy nhất. Chạy bằng `open science-cv/index.html`. Bản trên web: https://ngqacuongg.github.io/hoc-claude-code/science-cv/ (được liệt kê trong chương Lập trình của portfolio, `ME.build`).
- Bố cục dựa theo mẫu Typst `sciencecv` của Tuan Nguyen (https://github.com/tuannguyen8390/sciencecv, MIT), viết lại bằng HTML/CSS để người xem portfolio dùng được mà không cài gì. Giữ dòng ghi công ở chân trang.
- Form bên trái (mỗi mục một `details`, bật/tắt và đổi thứ tự được), trang A4 xem trước bên phải, `fit()` thu nhỏ tờ giấy và vạch chỗ ngắt trang (ước lượng, vùng chữ 267 mm mỗi trang). In bằng `window.print()`, `@media print` chỉ giữ phần CV.
- Dữ liệu lưu trong `localStorage`, khoá `science-cv-v1`; ngôn ngữ giao diện ở `science-cv-lang`. Xuất/Nhập JSON cùng định dạng; `fix()` gộp file nhập vào khuôn chuẩn và bỏ mọi thứ không phải chữ. Thẻ CSP chặn mọi kết nối mạng, nên đừng thêm `fetch`, font hay ảnh từ ngoài.
- Ô chữ hỗ trợ `*đậm*` và `_nghiêng_` (hàm `md`, luôn thoát HTML trước). Dữ liệu mẫu là người không có thật, email `example.com`: đừng đưa CV thật của người dùng vào file này vì repo công khai.
- CV thật của người dùng làm bằng bản Typst ở `~/Downloads/sciencecv` (ngoài repo), file chốt là `~/Downloads/Science CV_NQACuong.pdf`.

### `brief/`: trang xem todo-list buổi sáng
- `brief/index.html` là giao diện; `brief/build.py` gộp mọi `briefs/YYYY-MM-DD.json` rồi nhúng thẳng vào HTML, ghi ra `briefs/index.html`. Nhúng thay vì `fetch` để trang mở được bằng `file://` và trong Browser pane.
- Thư mục `briefs/` (dữ liệu, có nội dung trò chuyện) nằm trong `.gitignore`, không lên Pages. Bản trên web (https://ngqacuongg.github.io/hoc-claude-code/brief/) chỉ hiện dữ liệu mẫu.
- Dữ liệu do tác vụ định kỳ `morning-todo-brief` (8h sáng, `~/.claude/scheduled-tasks/morning-todo-brief/SKILL.md`) tạo. Đổi cấu trúc JSON thì sửa cả trang lẫn lời nhắn của tác vụ.
- Mở: `python3 -I brief/build.py && open briefs/index.html`. Trạng thái đã xong lưu ở `localStorage`, khoá `brief-v1`.

### `hoc-plugin/`: plugin Claude Code tự làm
- Plugin để học cấu trúc plugin, gồm skill `new-project` (`/hoc-plugin:new-project <tên> <mô tả>`) và hook `SessionStart` (`hooks/session-start.sh`) in tóm tắt repo, cùng hook `Stop` (`hooks/stop-remind-commit.sh`) nhắc khi còn file chưa commit. Cả hai hook chỉ chạy khi remote `origin` chứa `hoc-claude-code`.
- Marketplace nằm ở `.claude-plugin/marketplace.json` ở gốc repo (tên `hoc-claude-code`). Cài bằng `claude plugin marketplace add ./` rồi `claude plugin install hoc-plugin@hoc-claude-code`.
- Kiểm tra sau khi sửa: `claude plugin validate .` (marketplace), `claude plugin validate hoc-plugin`, và `claude --plugin-dir ./hoc-plugin plugin details hoc-plugin`.
- Khi sửa plugin thì tăng `version` ở cả `plugin.json` lẫn `marketplace.json`, vì người đã cài chỉ nhận bản cập nhật khi số phiên bản đổi.

### `nguoi-dan-vong/`: game Người Dẫn Vong, bản công khai chỉ có Hành trình 0 và chương một
- Game 3D (Three.js) đóng thành một file `index.html`, chạy bằng `open nguoi-dan-vong/index.html`. Dựng từ bản 22. `index.html` là file sinh ra, không sửa tay.
- Mã nguồn đủ các chương nằm ngoài repo: `~/Downloads/Game Des - Vietnam Belief and Culture/`. Artifact "Người Dẫn Vong - Hành trình 1" là bản đủ (chỉ người dùng mở được); portfolio để link tới bản đủ trong thư viện riêng đã khoá (`full` trong `ME.build`). Không đưa mã nguồn hay nội dung các chương sau lên repo này.
- Khi bản gốc được cập nhật: `python3 -I nguoi-dan-vong/build.py "<file zip hoặc thư mục mã nguồn>" nguoi-dan-vong/index.html`. Script chép `src/` ra thư mục tạm, cắt chữ và dữ liệu các chương sau rồi mới đóng gói, thêm thẻ CSP (chỉ cho font Google), và dừng nếu mã gốc đổi làm chỗ cắt không khớp hoặc còn sót chữ. Cần `uv` (tự tải Node tạm, không cài vào máy) và mạng.
- `--test` giữ lại `window.__g` cho máy chơi thử; bản đó chỉ ghi ra ngoài thư mục này, không đăng.
- Phần dựng hình các vùng khác (`thegioi.js`, `vung.js`, `dang.js`) vẫn còn trong file vì chỉ là hình, không có lời truyện.
- Giữ khoá lưu `ndv3d-1`. Bản đồ có Hoàng Sa và Trường Sa: không tự đổi. Bản 3D chưa có tiếng Anh.

### `deepvog/`: đo chuyển động mắt và aSPV từ video mắt
- `run.py`: chạy DeepVOG trên một video, bằng lệnh `uv run deepvog/run.py "<video>" --flen <mm> --sensor <cao,rộng mm>` (gọi `~/.local/bin/uv` nếu PATH thiếu). Thư viện khai báo ngay đầu file (PEP 723), uv tự cài Python 3.11 và TensorFlow 2.15; bản mới hơn không chạy được với mã gốc.
- Mã gốc (https://github.com/pydsgz/DeepVOG, GPL-3.0) không chép vào repo: script tải đúng commit `2b8644c` về `~/.cache/` rồi vá hai lỗi tương thích.
- Kết quả nằm cạnh video: `<tên>_deepvog.csv` (góc `yaw_deg`/`pitch_deg`, cột `keep` = nên giữ), `.mp4` (video phủ), `.json` (nhãn cầu, dùng lại bằng `--model`).
- Mặc định chuẩn hoá vectơ khi RANSAC chấm điểm, khác mã gốc: ổn định hơn và đúng hơn hoặc ngang trên mắt mô phỏng. `--original-fit` để chạy y như mã gốc.
- Video ghép hai mắt cạnh nhau (ví dụ 640 × 240): thêm `--half left` hoặc `--half right`, tính theo phía của ảnh chứ không phải mắt của người được đo.
- `marker.py`: tìm khung mà dấu + của máy VisualEyes lệch khỏi tâm đồng tử, để chọn video khó. Chạy `uv run deepvog/marker.py "<video hoặc thư mục>"` (`--limit` mặc định 4 px, `--every` mặc định 5 khung). Không dùng AI: dò bờ đồng tử theo tia rồi khớp elip bằng RANSAC. Ra `<tên>_marker.csv`, `<tên>_marker.png` (các khung lệch nhất) và `Tong hop_marker.csv` khi có nhiều video.
- Cột `wobble` là tâm elip xê dịch bao nhiêu khi bỏ một phần tư bờ; chỉ báo `off` khi độ lệch trừ `wobble` vẫn quá ngưỡng. Mi che nhiều thì độ lệch dọc (`dy`) vẫn kém chắc, cần nhãn tay.
- `marker.py` chỉ để sàng lọc. Khung mà đường kính đồng tử đổi đột ngột quá 6% bị xếp `unsure`, vì đó là elip bắt nhầm mi mắt chứ không phải máy sai; đừng bỏ luật này.
- `trace.py`: đo vị trí mắt và cỡ đồng tử ở mọi khung cho cả thư mục, dùng lại phép đo của `marker.py`. Ra `<tên>_trace.csv` (pixel, chưa đổi sang độ, chưa lọc; chỉ dùng dòng `good` = 1). Chạy lại thì bỏ qua video đã đo; khoảng 100 video mất chừng 20 phút. Dưới 3 video thì các nhân máy chia nhau khung của từng video.
- `trace3d.py`: đo lại tâm và cỡ đồng tử bằng 3DeepVOG (https://github.com/DSGZ-MotionLab/3DeepVOG, Apache-2.0, commit `13e07a3`), ổn định hơn `trace.py` khi mi che. Ra cùng định dạng `_trace.csv`, lấy dấu + từ `--base`. Chạy `~/.cache/3deepvog/venv/bin/python deepvog/trace3d.py "<thư mục video>" --base "<kết quả trace.py>" --out "<kết quả>"`; mã gốc ở `~/.cache/3deepvog/src`, không chép vào repo. Chạy từng video một: chạy song song không nhanh hơn và macOS có thể ngắt GPU.
- Không dùng góc xoáy (torsion) của 3DeepVOG trên loại video này: hai mắt không khớp và góc trôi dần. Chưa thử trên ca có xoáy đã xác nhận.
- `aspv.py`: tìm nhịp nystagmus trong kết quả `trace.py` và tính aSPV (px/giây) theo cửa sổ 5 giây, ít nhất 3 nhịp. Chạy `uv run deepvog/aspv.py "<thư mục trace>" --out "<kết quả>" --match Hallpike`. Ra `Tong hop_aspv.csv`, `Tung nhip_aspv.csv` và hình `<tên>_aspv.png`.
- `aspv.py` lọc liếc mắt bằng kiểm định dấu (`one_way`): quanh cửa sổ ±10 giây, nhịp cùng chiều phải trội hẳn nhịp ngược chiều (p ≤ 0,02, ít nhất 6 nhịp). Ngưỡng chọn trên chuyển động mắt thật bị đảo chiều ngẫu nhiên và bài Caloric, không chọn theo kết quả Dix-Hallpike; đừng chỉnh ngưỡng theo Dix-Hallpike. Báo nhầm giảm nhiều, đổi lại dễ bỏ sót nystagmus yếu hoặc chỉ kéo dài khoảng 5 giây. Số chưa lọc ở cột `unfiltered_aspv_px_s`; tắt bằng `--keep-gaze`.
- `aspv.py --phases "<bảng mốc.csv>"` tính riêng lúc nằm và lúc ngồi dậy, bỏ khoảng đang đổi tư thế. Mốc đọc từ khung hình (kính xê dịch nên mi và đồng tử đổi chỗ), chưa có người thứ hai kiểm tra; video không rõ mốc thì để trống, không đoán.
- Nhịp chỉ được tính khi cả hai mắt cùng trôi và giật (`confirmed`), vì nhiễu do mi thường chỉ có ở một mắt; `raw_*` là số chưa lọc. Pha nhanh được nhận ra bằng cách so với tốc độ trôi quanh đó, không so với 0. `ImgLeft`/`ImgRight` là phía của ảnh. Đối chứng: bài Calibration không được ra aSPV nào.
- `app.py` (trang ở `app.html`): app kéo thả chạy trên máy, gọi lần lượt `trace.py`, `trace3d.py`, `aspv.py` rồi vẽ kết quả cạnh video. Chạy `~/.cache/3deepvog/venv/bin/python deepvog/app.py --data "<thư mục ngoài repo>"`, mở ở http://127.0.0.1:8175/. Chỉ đo, không chẩn đoán; nhận video hai mắt cạnh nhau, dài từ 5 giây. Mỗi video một thư mục trong `--data`, thả lại video cũ thì mở kết quả cũ.
- App không tự tính gì thêm: số trên trang phải giống hệt khi chạy ba script bằng lệnh. Server chỉ nghe ở `127.0.0.1`, kiểm tra `Host`, `Origin` và cookie để trang web khác không đọc được video; đừng bỏ các kiểm tra này. `app.html` cũng lên GitHub Pages, nên CSP chỉ cho nối tới `127.0.0.1` và script dừng ở mọi địa chỉ khác, để video không bị gửi lên mạng. Sửa `app.html` thì chỉ cần tải lại trang, sửa `app.py` thì phải mở lại app.
- `label.py` (khuôn trang ở `label.html`): nhãn tay cho tâm đồng tử. `make "<thư mục>" --out "<trang.html>"` chọn 100 khung (90 khác nhau, 10 lặp lại) từ kết quả `marker.py`, xoá dấu + rồi nhúng ảnh vào trang; `score "<nhãn>_labels.json" --key "<trang>_key.csv"` so nhãn với dấu + và với `marker.py`. Chạy bằng `uv run` như trên.
- Người chấm bấm lên bờ đồng tử, trang tự khớp elip hoặc hình tròn. Giữ chấm "mù": không hiện dấu +, tên video hay trạng thái trong trang. Trang, khoá và nhãn chứa dữ liệu mắt nên phải để ngoài repo.
- Video mắt có thể là dữ liệu người bệnh: `.gitignore` chặn video và kết quả. Không commit chúng.

### `portfolio/`: đã chuyển sang repo riêng
- Trang cá nhân giờ ở repo `ngqacuongg/ngqacuongg.github.io`, thư mục máy `~/Downloads/ngqacuongg.github.io`, địa chỉ https://ngqacuongg.github.io/ . Mọi ghi chú về portfolio nằm trong CLAUDE.md của repo đó.
- Ở repo này, `portfolio/` chỉ còn các trang chuyển hướng (trang chính, `cv/`, hai bài trong `lessons/`) để link cũ không bị hỏng. Không sửa portfolio ở đây nữa.
- Chương "Học code" của portfolio vẫn trỏ về các dự án todo, pomodoro, brief của repo này và lấy commit mới nhất của repo này qua GitHub API.

## Bảo mật

- Các trang `todo/`, `pomodoro/`, `brief/`, `instagram/` có thẻ `Content-Security-Policy` chặn mọi kết nối mạng (`default-src 'none'`). Thêm font, ảnh hay `fetch` từ ngoài thì phải sửa CSP của trang đó.
- Nhánh `main` có ruleset `protect-main` (cấm xoá nhánh, cấm force push). Wiki và Projects đã tắt; Actions chỉ cho action của GitHub, token workflow chỉ đọc.

## Cách làm việc với người dùng

- Trả lời bằng **tiếng Việt**. Code, tên file và commit message có thể dùng tiếng Anh.
- Người dùng đang học, nên khi làm việc hãy giải thích ngắn gọn *vì sao* chọn cách làm đó, không chỉ đưa kết quả.

## Công cụ đã đồng bộ từ claude.ai

Các plugin và skill sau đã có sẵn trong phiên (đồng bộ từ tài khoản claude.ai). Nên dùng chúng thay vì tự làm thủ công:

- **Plugin `design`**: design-critique, accessibility-review, design-system, design-handoff, ux-copy, user-research, research-synthesis. Các connector Figma, Slack, Notion, Linear, Asana, Atlassian, Intercom cần xác thực qua `/mcp` trước khi dùng.
- **Plugin `bio-research`**: PubMed, bioRxiv, ChEMBL, ClinicalTrials, Open Targets, Consensus, cùng các skill scRNA-seq QC, scvi-tools, nextflow.
- **Anthropic skills**: docx, xlsx, pptx, pdf, docs, deep-research, learn, skill-creator.
- **Connector Google**: Drive, Docs, Sheets, Slides, Gmail, Calendar.

## Skill cài thêm (cấp người dùng)

- **`anatomy`** (https://github.com/wheresryan22/anatomy, MIT): giải thích một ý tưởng kỹ thuật bằng hình isometric tương tác (SVG, có thể thêm WebGL/3D) và in ra PDF A4. Gọi bằng `/anatomy <yêu cầu>`.
  - Cài ở `~/.claude/skills/anatomy` (git clone) nên dùng được ở mọi dự án và không nằm trong repo này. Cập nhật bằng `git -C ~/.claude/skills/anatomy pull`.
  - Cần Node.js ≥ 20.10, và Chrome hoặc Chromium để skill tự kiểm tra hình.
  - File hình tạo ra trong repo này sẽ được đăng công khai qua GitHub Pages khi push.
- **`find-skills`** (https://github.com/vercel-labs/skills): tìm và gợi ý skill trên https://skills.sh/ khi người dùng hỏi "có skill nào cho X không".
  - Cài ở `~/.claude/skills/find-skills` bằng cách chép tay `SKILL.md` (máy chưa có Node nên không chạy được `npx skills add`).
  - Skill gọi `npx skills find ...`, nên cần cài Node.js thì mới tìm kiếm được; khi chưa có Node, chỉ xem được bảng xếp hạng trên skills.sh.
- **`graphify`** (https://github.com/Graphify-Labs/graphify, Apache-2.0): biến một thư mục (code, tài liệu, PDF, ảnh) thành knowledge graph để hỏi đáp thay vì grep. Gọi bằng `/graphify .`; dòng lệnh có `graphify query "<câu hỏi>"`, `graphify path A B`, `graphify explain X`.
  - Cần CLI `graphify` (gói Python `graphifyy`, Python ≥ 3.10). Máy chỉ có Python 3.9 nên cài qua `uv` (`~/.local/bin/uv`, uv tự quản Python riêng): `uv tool install "graphifyy[pdf]"` (phần `[pdf]` thêm `pypdf` để đọc file PDF), rồi `graphify install` ghi skill vào `~/.claude/skills/graphify` và thêm một đoạn vào `~/.claude/CLAUDE.md`.
  - Cập nhật: `uv tool upgrade graphifyy && graphify install`. Gỡ: `graphify uninstall` rồi `uv tool uninstall graphifyy`.
  - Phần code phân tích tại máy (tree-sitter, không dùng LLM). Kết quả nằm ở `graphify-out/` (`graph.html`, `GRAPH_REPORT.md`, `graph.json`); nếu chạy trong repo này thì thêm `graphify-out/` vào `.gitignore` hoặc chấp nhận nó lên Pages.
- **`agent-skills`** (https://github.com/addyosmani/agent-skills, MIT): plugin gồm 25 skill quy trình làm phần mềm (spec, chia việc, TDD, review, debug, bảo mật, ship), lệnh `/spec`, `/plan`, `/build`, `/test`, `/review`, `/code-simplify`, `/ship`, `/webperf`, `/constraints`, và 4 agent (code-reviewer, security-auditor, test-engineer, web-performance-auditor).
  - Cài bằng `claude plugin marketplace add addyosmani/agent-skills` rồi `claude plugin install agent-skills@addy-agent-skills` (cấp người dùng). Cập nhật: `claude plugin marketplace update addy-agent-skills`.
  - Các script trong `hooks/` của repo không được `plugin.json` đăng ký nên không tự chạy.
- **`ponytail`** (https://github.com/DietrichGebert/ponytail): hiện chỉ có skill chính, đồng bộ từ claude.ai (`anthropic-skills:ponytail`). Bản plugin đầy đủ có thêm skill phụ và hook viết bằng Node, nên chưa cài vì máy chưa có Node.
- **`web-design-guidelines`** (https://github.com/vercel-labs/agent-skills/tree/main/skills/web-design-guidelines, quy tắc gốc MIT): soát code giao diện theo khoảng 100 quy tắc của Vercel (truy cập, focus, form, chuyển động, chữ, ảnh, hiệu năng, chế độ tối), trả lỗi dạng `file:dòng`. Gọi bằng `/web-design-guidelines todo/index.html` hoặc câu như "review UI".
  - Cài ở `~/.claude/skills/web-design-guidelines` bằng cách chép tay `SKILL.md` và `references/command.md`; SHA-256 của `command.md` khớp với số ghi trong `SKILL.md`. Cập nhật theo mục "Updating the Guidelines" trong `SKILL.md`.
  - Vài quy tắc viết cho React/Next (hydration, `useState`) hoặc cho chữ tiếng Anh (Title Case, ngôi thứ hai); với trang HTML thuần tiếng Việt thì bỏ qua các mục đó.
- **`claude-code-setup`** (plugin chính thức của Anthropic, https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup): skill `claude-automation-recommender` quét repo rồi gợi ý hook, skill, MCP, subagent nên dùng. Chỉ đọc, không sửa file. Gọi bằng câu như "recommend automations for this project".
  - Cài bằng `claude plugin install claude-code-setup@anthropic-plugin-directory` (cấp người dùng). Lưu ý: tên marketplace trên máy này là `anthropic-plugin-directory`, không phải `claude-plugins-official` như README ghi.

## Hướng dẫn và bộ nhớ từ claude.ai

<!-- Claude Code không đọc được trực tiếp custom instructions hoặc memory của claude.ai chat.
     Hãy dán nội dung đó vào mục này. -->
