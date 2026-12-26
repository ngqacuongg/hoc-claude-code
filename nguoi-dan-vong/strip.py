"""Tạo bản công khai (chỉ chương một) từ file gốc 5 chương của Người Dẫn Vong.
Dùng: python3 -I nguoi-dan-vong/strip.py <file gốc tải từ artifact> nguoi-dan-vong/index.html"""
import re,sys
L=open(sys.argv[1],encoding='utf-8').read().split('\n')
out=[];i=0;n_blocks=0
while i<len(L):
    l=L[i]
    if l.startswith('// ================= CHƯƠNG 2 ĐẾN 5: NỘI DUNG'):
        n_blocks+=1
        j=i
        while not L[j].startswith('const DIEU=[0,'): j+=1
        d=L[j]; m=re.match(r"(const DIEU=\[0,\[.*?\]),\[",d); assert m; out.append('// Bản công khai: chỉ có chương một.'); out.append(m.group(1)+'];')
        j+=1
        while not L[j].startswith('const CHU=[0,'): out.append(L[j]); j+=1
        c1=L[j][len('const CHU=[0,'):].rstrip().rstrip(','); assert c1.startswith('{') and c1.endswith('}'),c1
        k=j+1
        while not L[k].startswith('const SOCH='): k+=1
        assert L[k-1].rstrip().endswith('];'), L[k-1][-40:]
        out.append('const CHU=[0,'+c1+",{ten:''},{ten:''},{ten:''},{ten:''}];")
        i=k; continue
    out.append(l); i+=1
s='\n'.join(out); assert n_blocks==2
R=[
 (r"let MOCH=1,LIENKET={};try{MOCH=kep(+localStorage.getItem('ndv-mo')||(KQ.length?2:1),1,5)}catch(e){}","let MOCH=1,LIENKET={};",2),
 ("const moChuong=n=>{if(n>MOCH&&n<=5){MOCH=n;try{localStorage.setItem('ndv-mo',n)}catch(e){}}veBanDo()};","const moChuong=n=>veBanDo();",2),
 ("""(MOCH<5?'<button data-ch="0" class="phu">Mở hết để xem thử</button>':'')""","'<p class=\"nho\">Bản công khai chỉ có chương một. Chương hai tới năm đang khoá.</p>'",1),
 ("""(MOCH<5?"<button data-ch=\\"0\\" class=\\"phu\\">Unlock all chapters</button>":'')""","'<p class=\"nho\">This public version has chapter one only. Chapters two to five are locked.</p>'",1),
 ('<button class="main" data-c="2">Sang chương hai</button>','<button class="main" disabled>Chương hai đang khoá</button>',1),
 ('<button class="main" data-c="2">On to chapter two</button>','<button class="main" disabled>Chapter two is locked</button>',1),
 ('Năm chương. Nên đeo tai nghe.','Bản công khai: chương một. Nên đeo tai nghe.',1),
 ('Five chapters. Headphones recommended.','Public version: chapter one. Headphones recommended.',1),
]
for a,b,c in R:
    assert s.count(a)==c,(a[:50],s.count(a)); s=s.replace(a,b)
s=re.sub(r'<meta name="claude:search"[^>]*>\n','',s,count=1)
CSP='''<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src data: blob:; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="strict-origin-when-cross-origin">
'''
assert s.count('<meta charset="utf-8">\n')==1; s=s.replace('<meta charset="utf-8">\n','<meta charset="utf-8">\n'+CSP,1)
for w in ['Cái giường trải sẵn','A Páo','H’Lan']: assert w not in s, w
open(sys.argv[2],'w',encoding='utf-8').write(s)
