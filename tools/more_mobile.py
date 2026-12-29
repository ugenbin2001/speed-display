"""補充的移動式測速地點 → mobile_extra.json
1. 新竹市警察局移動式清單（附座標） 2. 臺中市移動式清單中 geocode_taichung.py 定位不出來的，改用警政署事故資料裡相同門牌／路口／里程的座標
用法: python3 more_mobile.py <seg.pkl> <acc.pkl> <新竹市頁面.html> <臺中市移動式.csv>      加 --check 用已知位置驗證"""
import sys,re,csv,json,math,html,pickle,collections,unicodedata,os,numpy as np,shapely
from shapely import STRtree
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));CN='零一二三四五六七八九十'
def nz(s):
    s=unicodedata.normalize('NFKC',s or '').replace('台','臺');s=re.sub(r'\s','',s)
    return re.sub(r'(\d)段',lambda m:CN[int(m[1])]+'段',s)
SEG=[s for s in pickle.load(open(sys.argv[1],'rb')) if s[1] or s[2]];G=shapely.from_wkb([s[5] for s in SEG]);TR=STRtree(G)
def D(a,b):return math.hypot(a[0]-b[0],(a[1]-b[1])*math.cos(math.radians(a[0])))*111195
def tangent(la,lo,road=None,R=60):
    """最近（或指定路名）道路的走向與距離"""
    k=math.cos(math.radians(la));best=None
    for i in TR.query(shapely.Point(lo,la).buffer(R/111195/k)):
        s=SEG[int(i)]
        if 'is_link' in s[4]:continue
        if road and not(s[1] and (s[1]==road or road.startswith(s[1]) or s[1].startswith(road)) or any(r==road for _,r in s[2])):continue
        xy=np.asarray(G[int(i)].coords);x=(xy[:,0]-lo)*k*111195;y=(xy[:,1]-la)*111195;dx,dy=np.diff(x),np.diff(y);L=dx*dx+dy*dy+1e-9
        t=np.clip(-(x[:-1]*dx+y[:-1]*dy)/L,0,1);d=np.hypot(x[:-1]+t*dx,y[:-1]+t*dy);j=int(d.argmin())
        if d[j]<R and (not best or d[j]<best[0]):best=(float(d[j]),math.degrees(math.atan2(dx[j],dy[j]))%360)
    return best
NOM={'北':0,'東':90,'南':180,'西':270}
def direction(t):
    t=re.sub(r'快車道|慢車道|側車道|車道|方向','',t)
    if re.search('雙向|南北|東西|東、西|、',t):return None
    m=re.search('[東西南北][往向]([東西南北])$',t) or re.fullmatch('往?([東西南北])[下上向]?',t)
    if t in('南下','北上'):return {'南下':180,'北上':0}[t]
    return NOM[m[1]] if m else None
def heading(la,lo,w,road=None):
    if w is None:return None
    b=tangent(la,lo,road) or tangent(la,lo)
    if not b:return None
    a=min((b[1],(b[1]+180)%360),key=lambda a:abs((a-w+540)%360-180));return round(a)%360 if abs((a-w+540)%360-180)<=60 else None
R_='[一-鿿]+?(?:大道|路|街)(?:[一二三四五六七八九十]段)?'
ACC=[a for a in pickle.load(open(sys.argv[2],'rb')) if a[3].startswith('臺中市')];IDX=collections.defaultdict(list)
for a in ACC:
    t=re.sub(r'\s','',a[3]);m=re.match('臺中市(.{1,2}區)',t)
    if m:IDX[m[1]].append((a[0],a[1],t[len(m[0]):]))
def parse(p):
    p=re.sub(r'\([^)]*\)','',nz(p));p=re.sub('^.{1,2}區','',p);m=re.match(R_,p);return (p,m[0]) if m else (p,None)
def find(Dn,place):
    """回傳 (緯度,經度,路名,方法)"""
    p,r=parse(place)
    if not r:return None
    q=[]
    n=re.search(re.escape(r)+r'(?:(\d+)巷)?(\d+)(?:之\d+|-\d+)?號',p);l=re.search(re.escape(r)+r'(\d+)巷',p)
    km=re.search(r'(\d+(?:\.\d+)?)(?:公里|K|k)',p);o=re.search(re.escape(r)+r'.*?(?:與|近|/|、)('+R_+')',p)
    if n and '對' not in p:q=[a for a in IDX[Dn] if re.search(re.escape(r)+(n[1]+'巷' if n[1] else '')+n[2]+r'(?:之\d+|-\d+)?號',a[2])];how='門牌'
    elif n:q=[a for a in IDX[Dn] if re.search(re.escape(r)+(n[1]+'巷' if n[1] else '')+n[2]+r'(?:之\d+|-\d+)?號',a[2])];how='門牌對面'
    elif o:
        x=re.sub('^.*?區','',o[1]);b=lambda s:re.sub('[一二三四五六七八九十]段$','',s);q=[a for a in IDX[Dn] if '/' in a[2] and r in a[2] and b(x) in a[2]];how='路口'
    elif l:q=[a for a in IDX[Dn] if re.search(re.escape(r)+l[1]+'巷(?!\\d)',a[2]) and not re.search(l[1]+r'巷\d+(?:弄|號)',a[2])];how='巷口'
    else:return None
    if not q:return None
    la,lo=float(np.median([a[0] for a in q])),float(np.median([a[1] for a in q]));sp=[D((la,lo),a) for a in q]
    if np.median(sp)>60:return None     # 紀錄彼此差太遠，不可靠
    b=tangent(la,lo,r,60)
    if not b:return None                # 不在地址寫的那條路上
    return la,lo,r,how
if __name__=='__main__':
    E=json.load(open(HERE+'/extra.json'))
    if '--check' in sys.argv:
        r=collections.defaultdict(list);bad=[]
        for x in E:
            m=re.match('.{1,2}區',x[6])
            if not m or x[8]!='m':continue
            f=find(m[0],x[6])
            if f:d=D(f,x);r[f[3]].append(d);d>150 and bad.append((round(d),x[6],f[3]))
        for k,v in r.items():print(k,len(v),'中位數',round(np.median(v)),'150公尺內',round(np.mean([a<150 for a in v]),3))
        print(bad[:12]);raise SystemExit
    out=[]
    h=open(sys.argv[3],encoding='utf-8').read();tb=[t for t in re.findall(r'<table.*?</table>',h,re.S) if '(移動式)' in t][-1];n=0
    for tr in re.findall(r'<tr.*?</tr>',tb,re.S):
        c=[re.sub(r'\s+','',html.unescape(re.sub('<[^>]+>','',x))) for x in re.findall(r'<t[dh].*?</t[dh]>',tr,re.S)]
        if len(c)<4 or not re.fullmatch(r'\d+\.\d+',c[2]):continue
        lo,la=float(c[2]),float(c[3]);b=re.findall(r'[(（]([^)）]*)[)）]',c[0]);w=next((direction(x) for x in b if direction(x) is not None),None)
        if w is None and (m:=re.search('往([東西南北])(?![一-鿿]*[路街])',c[0])):w=NOM[m[1]]
        out.append([[la,lo,int(c[1]) if c[1].isdigit() else 0,heading(la,lo,w),'可能有移動式測速','新竹市',c[0],'','m'],'https://tra6.hccp.gov.tw/trafficweb/pages/camera',None]);n+=1
    print('新竹市',n);bad=[];ok=0;st=collections.Counter()
    from collections import defaultdict
    have={nz(re.sub(r'\([^)]*\)','',nz(x[6]))) for x in E}
    for r in list(csv.reader(open(sys.argv[4],encoding='utf-8-sig')))[1:]:
        if len(r)<6:continue
        i,_,Dn,pl,dt,sp=r[:6];nm=nz(Dn+pl)
        if re.sub(r'\([^)]*\)','',nm) in have:ok+=1;continue
        f=find(Dn,pl)
        if not f:bad.append({'city':'臺中市','place':Dn+pl,'types':['mobile'],'need':'座標','why':'官方清單沒有座標，門牌與事故資料都對不到'});continue
        st[f[3]]+=1;m=re.match(r'\d+',sp)
        out.append([[round(f[0],6),round(f[1],6),int(m[0]) if m else 0,heading(f[0],f[1],direction(nz(dt)),f[2]),'可能有移動式測速','臺中市',Dn+unicodedata.normalize('NFKC',pl),dt,'m'],'https://data.gov.tw/dataset/170672','2026-12-24'])
    json.dump(out,open(HERE+'/mobile_extra.json','w'),ensure_ascii=False,indent=0);json.dump(bad,open(HERE+'/unlocated.json','w'),ensure_ascii=False,indent=0)
    print('臺中 已有',ok,'新定位',dict(st),'仍找不到',len(bad));print([b['place'] for b in bad][:70])
