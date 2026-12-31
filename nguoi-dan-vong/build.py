"""Dựng bản công khai (Hành trình 0 và chương một) từ mã nguồn game 3D Người Dẫn Vong.

Dùng: python3 -I nguoi-dan-vong/build.py <file zip hoặc thư mục mã nguồn> nguoi-dan-vong/index.html
Thêm --test để giữ window.__g cho máy chơi thử; bản đó không được đăng.

Script chép src/ ra thư mục tạm, cắt nội dung các chương sau ngay trong mã nguồn rồi mới
đóng gói, nên file công khai không chứa chữ của các chương đó. Mỗi chỗ cắt đều phải khớp
đúng số lần đã ghi; mã gốc đổi thì script dừng lại thay vì cắt thiếu.
Cần uv (tải Node tạm) và mạng (npm tải three, esbuild đúng theo package-lock.json).
"""
import os, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

NODE = 'nodejs-wheel==24.19.0'
CAM = ['A Páo', 'H’Lan', 'Sa Rên', 'Hạ Quang', 'Bếp lạnh', 'Sene Dolta', 'bỏ mả', 'Khmer', 'Gia Rai', 'Hmông']
CSP = '''<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src data: blob:; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="strict-origin-when-cross-origin">
'''


class Tep:
    """Một tệp nguồn; mọi phép sửa đều kiểm tra là có khớp."""

    def __init__(self, thu_muc, ten):
        self.p, self.ten = thu_muc / ten, ten
        self.s = self.p.read_text(encoding='utf-8')

    def thay(self, cu, moi, n=1):
        co = self.s.count(cu)
        assert co == n, f'{self.ten}: cần {n} chỗ, thấy {co}: {cu[:70]}'
        self.s = self.s.replace(cu, moi)

    def cat(self, dau, cuoi, moi=''):
        """Thay đoạn từ `dau` tới ngay trước `cuoi` (None = hết tệp)."""
        assert self.s.count(dau) == 1, f'{self.ten}: {self.s.count(dau)} chỗ bắt đầu bằng {dau[:70]}'
        a = self.s.index(dau)
        b = len(self.s) if cuoi is None else self.s.find(cuoi, a + len(dau))
        assert b > a, f'{self.ten}: không thấy chỗ kết thúc {cuoi[:70]}'
        self.s = self.s[:a] + moi + self.s[b:]

    def giu_muc(self, dau, cuoi, khoa):
        """Trong object viết từ sau `dau` tới trước `cuoi`, chỉ giữ các mục có tên trong `khoa`."""
        assert self.s.count(dau) == 1, f'{self.ten}: {dau[:70]}'
        a = self.s.index(dau) + len(dau)
        b = self.s.index(cuoi, a)
        muc = tach_muc(self.s[a:b])
        thieu = [k for k in khoa if k not in muc]
        assert not thieu, f'{self.ten}: thiếu mục {thieu} sau {dau}'
        self.s = self.s[:a] + ',\n'.join(muc[k] for k in khoa) + self.s[b:]

    def ghi(self):
        self.p.write_text(self.s, encoding='utf-8')


def tach_muc(s):
    """Tách "a:…,b:…" ở mức ngoài cùng, hiểu chuỗi và template lồng nhau."""
    ds, i, dau, ngan = [], 0, 0, []
    while i < len(s):
        c = s[i]
        dinh = ngan[-1] if ngan else ''
        if dinh in ("'", '"', '`'):
            if c == '\\':
                i += 1
            elif c == dinh:
                ngan.pop()
            elif dinh == '`' and s.startswith('${', i):
                ngan.append('{')
                i += 1
        elif c in '\'"`([{':
            ngan.append(c)
        elif c in ')]}':
            assert ngan and ngan.pop() + c in ('()', '[]', '{}')
        elif c == ',' and not ngan:
            ds.append(s[dau:i])
            dau = i + 1
        i += 1
    assert not ngan, 'ngoặc không đóng'
    ds.append(s[dau:])
    return {re.match(r'\w+', d.strip())[0]: d.strip() for d in ds if d.strip()}


def cat_ma(src, thu):
    f = Tep(src, 'chuyen.js')
    f.cat("chu:['S',", '}];', "chu:['S','','','',''],chuong:['Mộ gió','','','',''],noi:['Xóm chài Quảng Ngãi','','','','']")
    f.ghi()

    f = Tep(src, 'phan2.js')
    f.cat('HANHTRINH.push(', 'const HT2=', 'const DIEU=[];\n')
    f.thay('const HT2=[6,8],SAU={1:2,2:3,3:4,4:5,5:7,7:6,6:8},', 'const HT2=[],SAU={},')
    f.cat('Object.assign(KNLAM,{den(){', 'const luuT={};')
    f.cat("VUNGAO.v={2:'khmer'", ';if(canhN', "VUNGAO.v='nam'")
    f.cat('const CHUTU=[', 'const capKN=')
    f.thay("(goc?'Chương sau':'Chưa dựng'):''", "'Đang khoá':'Đang khoá'")
    f.thay('Coi đường phía trước', 'Coi tiếp')
    f.cat("$('chon').onclick=moChon;", None, "$('chon').onclick=moChon;\nconst CH_={1:{ten:'Mộ gió',kn:['chao','goi','quay','go'],hoi:{ds:{},tl:{}},ket:['',''],hieu:''}},trongPhong=()=>null;\n")
    f.cat('function moChon(){', "$('chon').onclick", '''function moChon(){const D=$('dung');D.innerHTML=`<h2>Chọn chương</h2><p>Bản công khai có Hành trình 0 và chương một. Các chương sau đang khoá.</p><div class="cchon"><button data-ch="0"><small>Hành trình 0</small>Cây đèn của bà</button><button data-ch="1"><small>Chương 1</small>Mộ gió</button></div><div class="hang"><button data-c="tiep">Đóng</button></div>`;D.showModal();D.querySelectorAll('[data-ch]').forEach(b=>b.onclick=()=>{D.close();if(b.dataset.ch==='0')return batDau(0);if(!NV.ten){const d=doc();if(d)NV={...moiNV(),...d.nv}}am.mo();napChuong(1);NV.kn={};quaChuong1();$('dau').hidden=true;TT.dau=0;vaoChoi()})}
''')
    f.ghi()

    f = Tep(src, 'phan3.js')
    f.giu_muc('Object.assign(LINK,{', '});\nObject.assign(TUC', ['sucuong', 'khaole'])
    f.giu_muc('Object.assign(TUC,{', '});', ['tuanui', 'khaole'])
    f.giu_muc('const TDAT={', '};\nconst DIA=', ['1'])
    f.giu_muc('const DIA={', '},NHAND=', ['1'])
    f.giu_muc('NHAND={', '};', ['1'])
    f.thay('Con đã đọc được thế đất ${dm} trên 6 nơi. Đọc tới đâu, mạch sáng tới đó.', 'Con đã đọc được thế đất ở xóm chài. Mạch ở đó sáng rồi.')
    f.thay('Mỗi vùng có một phiến đá la bàn. Đọc được thế đất ở đâu thì mạch sáng ở đó.', 'Xóm chài có một phiến đá la bàn. Đọc được thế đất thì mạch sáng lên.')
    f.thay(',c=k==1?null:CH_[k]', '')
    f.thay("${k==1?'Chương 1, xóm chài Quảng Ngãi':k==6?'Hành trình 2, đồng bằng sông Hồng':`Chương ${k}, ${c.vung}`}", 'Chương 1, xóm chài Quảng Ngãi')
    f.ghi()

    f = Tep(src, 'phan4.js')
    f.cat(",[2,'Phum Khmer'", ';\nconst TUCDS', ']')
    f.thay(",chieng:'xoang',thua:'vanhuy'}", '}')
    f.thay(",7:'Bữa cơm đầu tiên'}", '}')
    f.thay(",7:'Xóm chài, sáng hôm sau'}", '}')
    f.thay('THUTU=[0,1,2,3,4,5,7,6,8]', 'THUTU=[0,1]')
    f.cat(",KE5='", ';\nconst KNGHI', '')
    f.thay('k===5?[KE5]:', '')
    f.cat(",den:'Cắm gần", '};')
    f.cat("${ht.n>1?'<h4>Đang hỏi", '<h4>Bóng của con')
    f.ghi()

    (src / 'phan5.js').write_text('', encoding='utf-8')

    f = Tep(src, 'hinhso.js')
    f.giu_muc('export const TRANH={', '\n};\n', ['ngoai', 'chao', 'tenhon', 'quaymat', 'mogio', 'ca', 'linuoc', 'khaole', 'tuanui'])
    f.cat('export const TRANHKN={', '// cảnh từng nơi', 'export const TRANHKN={chao:TRANH.chao,goi:TRANH.tenhon,quay:TRANH.quaymat,go:TRANH.ca};\n')
    f.giu_muc('export const NOIVE={', '};\nNOIVE[8]', ['1'])
    f.cat('NOIVE[8]=', 'NOIVE[0]=')
    f.cat('NOIVE[7]=', '// chân dung con')
    f.giu_muc('export const CONGHI={', '};', ['duongam', 'linuoc', 'honvia', 'ngoai', 'chao', 'tenhon', 'quaymat', 'mogio', 'ca', 'khaole', 'tuanui'])
    f.ghi()

    f = Tep(src, 'choi.js')
    f.thay('return d&&d.v===1&&d.nv&&d.s?d:null', 'return d&&d.v===1&&d.nv&&d.s&&!(d.ch>1)?d:null')
    f.cat('const LOAI2={', 'const sauGuc=', 'const LOAI2={};\n')
    f.thay("s&&s.k==='tran'?'Đánh chiêng xong là chạy, đừng đứng một chỗ.':", '')
    f.thay("for(const k of['den','chieng','nam','thua','doc'])$('kn-'+k).onclick=()=>dungKN(k);", '')
    f.cat("if(k==='Digit5')dungKN('den')", "if(k==='Space')luot()")
    f.thay('1 đến 9', '1 đến 4')
    # lỗi của bản 22: đám tang chạy hai lần vì hoiBa không báo là cảnh đã bắt đầu; bản gốc sửa rồi thì bỏ dòng này
    f.thay('S.co.b0=5;luu();dam()', 'S.co.b0=5;S.dang=1;luu();dam()')
    f.thay('Coi đường phía trước', 'Coi tiếp')
    f.thay("i===1?'Chương sau':''", "'Đang khoá'")
    f.thay(' điều đã hiểu qua chương sau, và qua cả những hành trình sau này.', ' điều đã hiểu.')
    if not thu:
        f.cat('window.__g={', 'for(const k in KN){const u')
    f.ghi()

    f = Tep(src, 'khung.html')
    f.cat('<button class="k" id="kn-den"', '<button class="k" id="luot"')
    f.cat('<meta name="claude:search"', '<link rel="stylesheet"')
    f.thay('<title>Người Dẫn Vong - Hành trình 1</title>', '<title>Người Dẫn Vong</title>')
    f.thay('Hành trình 0, 1 và chương đầu của 2', 'Bản công khai: Hành trình 0 và chương một')
    f.thay('<meta charset="utf-8">', '<meta charset="utf-8">\n' + CSP)
    f.ghi()


def cau_viet(src):
    """Các đoạn chữ tiếng Việt trong mã nguồn, tính cả chữ giữa các thẻ HTML."""
    ra = set()
    for p in sorted(src.iterdir()):
        if p.name.startswith('_') or p.suffix not in ('.js', '.html'):
            continue
        for d in p.read_text(encoding='utf-8').split('\n'):
            if d.strip().startswith('//'):
                continue
            for c in re.split(r"['\"`<>{}|$]", d):
                c = c.strip()
                if len(c) >= 8 and re.search('[À-ỹđĐ]', c):
                    ra.add(c)
    return ra


def chay(lenh, cwd):
    r = subprocess.run(lenh, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if r.returncode:
        sys.exit(f'Lỗi khi chạy {" ".join(map(str, lenh))}\n{r.stdout}')


def main():
    thu = '--test' in sys.argv
    ts = [a for a in sys.argv[1:] if a != '--test']
    if len(ts) != 2:
        sys.exit(__doc__)
    nguon, dich = Path(ts[0]).resolve(), Path(ts[1]).resolve()
    if thu and dich.parent == Path(__file__).resolve().parent:
        sys.exit('Bản --test không được ghi vào thư mục công khai.')
    uv = shutil.which('uv') or str(Path.home() / '.local/bin/uv')
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        if nguon.is_file():
            with zipfile.ZipFile(nguon) as z:
                z.extractall(t / 'zip')
            nguon = next((t / 'zip').glob('**/xay.mjs')).parent
        lam = t / 'lam'
        shutil.copytree(nguon / 'src', lam / 'src', ignore=shutil.ignore_patterns('_*'))
        for ten in ('xay.mjs', 'package.json', 'package-lock.json'):
            shutil.copy(nguon / ten, lam / ten)
        goc = cau_viet(lam / 'src')
        cat_ma(lam / 'src', thu)
        x = Tep(lam, 'xay.mjs')
        x.thay("format: 'iife'", "format: 'iife', charset: 'utf8'")
        x.ghi()
        con = '\n'.join(cau_viet(lam / 'src'))
        bo = {c for c in goc if c not in con}  # bỏ qua chữ mà chương một cũng dùng
        node = [uv, 'tool', 'run', '--from', NODE]
        chay(node + ['npm', 'ci', '--ignore-scripts', '--no-audit', '--no-fund'], lam)
        chay(node + ['node', 'xay.mjs'], lam)
        s = (lam / 'index.html').read_text(encoding='utf-8')
    doc = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m[1], 16)), s)
    lot = [c for c in sorted(bo) if c in doc] + [c for c in CAM if c in doc]
    if lot:
        sys.exit('Còn sót chữ của các chương khoá:\n' + '\n'.join(lot))
    assert len(bo) > 500, f'chỉ thấy {len(bo)} đoạn bị cắt, bước kiểm tra có vẻ hỏng'
    assert thu or '__g' not in s
    dich.write_text(s, encoding='utf-8')
    print(f'Đã ghi {dich} ({len(s.encode()) // 1024} KB). Đã cắt {len(bo)} đoạn chữ, không sót đoạn nào.')


main()
