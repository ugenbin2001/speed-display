"""警政署交通事故資料（12818、13139、172969、177136）中，每件事故的座標、路名與速限 → acc.pkl
用法: 在下載資料夾執行 python3 accident_limits.py"""
import zipfile,csv,io,sys,re,pickle,glob
from concurrent.futures import ProcessPoolExecutor as P
def nz(s):
    s=(s or '').replace('台','臺').translate(str.maketrans('０１２３４５６７８９','0123456789'))
    for a,b in zip('123456789','一二三四五六七八九'):s=re.sub(a+'(?=段)',b,s)
    return s
def one(a):
    f,n=a;o=[];z=zipfile.ZipFile(f)
    with z.open(n) as h:
        for r in csv.DictReader(io.TextIOWrapper(h,'utf-8-sig',errors='replace')):
            if (r.get('當事者順位') or '').strip() not in('1','1.0'):continue
            try:o.append((float(r['緯度']),float(r['經度']),int(float(r['速限-第1當事者'])),nz(r['發生地點']),(r['道路類別-第1當事者-名稱'] or '')[:2]))
            except Exception:pass
    return f+'/'+n,o
if __name__=='__main__':
    J=[]
    for f in sorted(glob.glob('1*_*')):
        if zipfile.is_zipfile(f):J+=[(f,n) for n in zipfile.ZipFile(f).namelist() if n.lower().endswith('.csv') and not re.search('manifest|schema|file.csv',n)]
    print(len(J),J[:3])
    A=set()
    with P() as e:
        for n,o in e.map(one,J):A|=set(o)
    A=sorted(A);print(len(A),A[:3],A[len(A)//2]);pickle.dump(A,open('acc.pkl','wb'))
