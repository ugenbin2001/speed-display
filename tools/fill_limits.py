"""替公告沒寫速限的地點補上該路段速限，寫成 limits.json。查不到或來源互相矛盾的一律給 0 並記下原因。
來源：道路圖資速限(osm)、同一條路 1 公里內測速點的公告速限(near)、警政署事故資料記載的速限(accident)、臺北市道路速限表(taipei)
用法: python3 fill_limits.py <seg.pkl> <acc.pkl> <臺北市速限表.csv>      加 --check 用已知速限的測速點驗證"""
import sys,os,csv,json,math,re,collections,pickle,numpy as np,shapely
from shapely import STRtree
from scipy.spatial import cKDTree
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C=json.load(open(HERE+'/cameras.json'))
def nz(s):
    s=(s or '').replace('台','臺');s=s.translate(str.maketrans('０１２３４５６７８９','0123456789'))
    for a,b in zip('123456789','一二三四五六七八九'):s=re.sub(a+'(?=段)',b,s)
    return s
def load():
    S=pickle.load(open(sys.argv[1],'rb'));G=shapely.from_wkb([s[5] for s in S]);return S,G,STRtree(G)
def adiff(a,b):return abs((a-b+540)%360-180)
def ref(s):
    return [x[1] for x in s[2] if x[1]]
def rname(s):
    # 國道用編號，其他用路名（沒有就用省道編號）
    if s[0]=='motorway':
        r=sorted(x[1] for x in s[2] if x[1]);return 'M:'+(r[0] if r else s[1])
    return s[1] or ('R:'+ref(s)[0] if ref(s) else '')
RN=re.compile(r'臺\s*(\d+)\s*([甲乙丙丁戊己庚]?)\s*線')
def roads(S,G,TR,c,R=45):
    """c 所在道路的候選：[(路名, 距離, 線段, 該方向是否順向)]"""
    la,lo,h=c[0],c[1],c[3];k=math.cos(la*math.pi/180);P=shapely.Point(lo,la);a=nz(c[6])
    o=[]
    for i in TR.query(P.buffer(R/111195/k)):
        i=int(i);s=S[i];g=G[i];xy=np.asarray(g.coords);x=(xy[:,0]-lo)*k*111195;y=(xy[:,1]-la)*111195
        dx,dy=np.diff(x),np.diff(y);L=dx*dx+dy*dy+1e-9;t=np.clip(-(x[:-1]*dx+y[:-1]*dy)/L,0,1);d=np.hypot(x[:-1]+t*dx,y[:-1]+t*dy);j=int(d.argmin())
        if d[j]>R or 'is_link' in s[4]:continue
        b=math.degrees(math.atan2(dx[j],dy[j]))%360;fw=None
        if h is not None:
            e=adiff(b,h)
            if 35<e<145:continue
            fw=e<=35
        n=rname(s);nm=0
        if n and s[1] and s[1] in a:nm=2
        elif s[1] and re.sub('[一二三四五六七八九十]段$','',s[1]) in a:nm=1.5
        elif any((m[0]+m[1]) in ref(s) for m in RN.findall(a)):nm=1.5
        o.append((n,float(d[j]),i,fw,nm))
    return o
def main(S,G,TR,c):
    """依序選：地址寫到的路名、距離。方向不明時回傳所有地址寫到的路。"""
    o=roads(S,G,TR,c)
    if not o:return []
    mx=max(x[4] for x in o)
    if mx>=1.5:o=[x for x in o if x[4]>=1.5]
    o.sort(key=lambda x:x[1])
    if c[3] is not None:
        n=o[0][0];return [x for x in o if x[0]==n]
    return o
def osm(S,q):
    v=set()
    for n,d,i,fw,nm in q:
        f,b=S[i][3]
        v|={f,b} if fw is None else {f if fw else b}
    v.discard(None);return v
S,G,TR=load()
K=[c for c in C if c[2] and c[8] in 'fp' and c[4]!='區間測速'];Q=[main(S,G,TR,c) for c in K];N=[q[0][0] if q else '' for q in Q]
by=collections.defaultdict(list)
for i,n in enumerate(N):
    if n:by[n].append(i)
def D(a,b):return math.hypot(a[0]-b[0],(a[1]-b[1])*math.cos(a[0]*math.pi/180))*111195
def near(c,n,R,skip=None):
    o=[]
    for j in by.get(n,()):
        k=K[j]
        if j==skip or skip is not None and D(c,k)<30 and k[3]==c[3]:continue
        d=D(c,k)
        if d<=R:o.append((d,k[2],k))
    return o
def fway(c,n,skip=None):
    """國道：同方向前後最近各一支都一樣才算"""
    o=[x for x in near(c,n,15000,skip) if c[3] is not None and x[2][3] is not None and adiff(c[3],x[2][3])<70];f=[x for x in o if math.cos(math.radians(c[3]-math.degrees(math.atan2((x[2][1]-c[1])*.91,x[2][0]-c[0]))))>0];b=[x for x in o if x not in f]
    if f and b:
        f=min(f,key=lambda x:x[0]);b=min(b,key=lambda x:x[0])
        if f[1]==b[1]:return f[1]
        for x,y in((f,b),(b,f)):
            if x[0]<500 and y[0]>1500:return x[1]
A=[a for a in pickle.load(open(sys.argv[2],'rb')) if a[2]%10==0 and 20<=a[2]<=110 and 21<a[0]<27 and 118<a[1]<123]
XY=np.array([(a[0]*111195,a[1]*101500) for a in A]);KT=cKDTree(XY)
_c={}
def first(t):
    if t not in _c:
        x=re.split(r'\s*/\s*|與|和(?=[^平])',t)[0];_c[t]=x
    return _c[t]
def base(n):return re.sub('[一二三四五六七八九十]+段$','',n)
def keys(S,q,n):
    k={n} if n[:2] not in('M:','R:') else set()
    for x in q:
        if x[0]==n:
            for net,r in S[x[2]][2]:
                m=re.match(r'(\d+)([甲乙丙丁戊己庚]?)$',r)
                if m:k|={f'臺{r}線',f'臺{m[1]}{m[2]}線'} if 'provincial' in net.lower() or 'TW:' in net else set()
    return k
def acc(S,c,q,n,R=250):
    """事故紀錄：同一條路、附近的速限投票。回傳 (速限, 票數, 占比)"""
    ks=keys(S,q,n);ks|={base(k) for k in ks if len(base(k))>2}
    v=collections.Counter()
    if n.startswith('M:'):
        num=n[2:];ks={f'國道{num}號',f'國道{"零一二三四五六七八九十"[int(num)]}號' if num.isdigit() and int(num)<11 else 'xx'}
    if not ks:return 0,0,0
    for i in KT.query_ball_point((c[0]*111195,c[1]*101500),R):
        a=A[i]
        if any(k in first(a[3]) for k in ks):v[a[2]]+=1
    if not v:return 0,0,0
    l,m=v.most_common(1)[0];return l,sum(v.values()),m/sum(v.values())
TP={}   # 臺北市：表列路段的速限；沒列的是 50（表內註明的市區基準）。有分段或分車道的不採用
for r in list(csv.reader(open(sys.argv[3],encoding='cp950')))[1:]:
    for n in re.split('[、,]',nz(re.sub('[(（].*?[)）]','',r[2])).replace('含','')):
        v=re.findall(r'\d+',r[3]);TP[n]=int(v[0]) if len(v)==1 and '(' not in r[2] and '（' not in r[2] else 0
def taipei(n):
    if n[:2] in('M:','R:') or re.search('高架|快速|隧道|橋',n):return 0
    for k,v in TP.items():
        if base(k) and (base(k)==base(n)) :return v
    return 50
def one(c,q,n,skip=None):
    """一條路：回傳 (速限, 來源們) 或 (0, 原因)"""
    e={}
    v=osm(S,[x for x in q if x[0]==n])
    if len(v)==1:e['osm']=v.pop()
    if n[:2]=='M:':
        w=fway(c,n,skip)
        if w:e['near']=w
    else:
        w={x[1] for x in near(c,n,1000,skip)}
        if len(w)==1:e['near']=w.pop()
    l,k,sh=acc(S,c,q,n)
    if k<3:l,k,sh=acc(S,c,q,n,800)   # 郊區事故少，放寬到 800 公尺
    if k>=3 and sh>=.7:e['accident']=l
    if c[5]=='臺北市' and (t:=taipei(n)):e['taipei']=t
    if not e:return 0,'事故紀錄的速限不一致' if k>=3 else '圖資沒有速限'
    t=collections.Counter(e.values()).most_common()
    if len(t)>1 and (t[0][1]<2 or t[0][1]==t[1][1] or 'accident' in e and e['accident']!=t[0][0]):return 0,'來源的速限不一致：'+'、'.join(f'{k} {x}' for k,x in e.items())
    return t[0][0],'+'.join(k for k,x in e.items() if x==t[0][0])
NUM={'一':'1','二':'2','三':'3','四':'4','五':'5','六':'6','八':'8','十':'10'};FW=[]
for r in csv.reader(open(HERE+'/tools/freeway_limits.csv',encoding='cp950')):
    m=re.match(r'國道(\d+)(號|甲)',r[0])
    if m:FW.append((m[1]+m[2].replace('號',''),r[1],int(r[2])))
def freeway(a):
    """高速公路局各路段速限表（tools/freeway_limits.csv），依路線、方向、里程查"""
    m=re.match(r'國道([一二三四五六八十\d]+)號?(甲)?(?:線|號)?.*?(\d+(?:\.\d+)?)\s*(?:公里|[Kk])',a.replace(' ',''))
    if not m or re.search('匝道|環道|高架|交流道',a):return 0
    w=NUM.get(m[1],m[1])+(m[2] or '');k=float(m[3]);S_='南' in a;v=0
    if w=='1':return 100 if k<(155.6 if S_ else 155) else 110 if k<356 else 100 if k<371 else 80 if k<373 else 60
    if w=='3':return 90 if k<35 else 100 if k<43 else 110
    t=[x for x in FW if x[0]==w]
    if len(t)==1:return t[0][2]
    for _,seg,l in t:
        b=re.search(r'\((\d+)K\)以(.)',seg)
        if b and (k<int(b[1]))==(b[2] in '西北'):v=l
    return v
def limit(c,q,skip=None):
    if v:=freeway(c[6]):return v,'freeway'
    if not q:return 0,'對不到道路'
    ns=list(dict.fromkeys(x[0] for x in q if x[0]))
    if not ns:return 0,'道路沒有名稱'
    r=[one(c,q,n,skip) for n in ns]
    for x in r:
        if not x[0]:return x if len(r)==1 else (0,'路口其中一條路：'+x[1])
    if len({x[0] for x in r})>1:return 0,'路口兩條路速限不同'
    return r[0][0],min((x[1] for x in r),key=lambda s:s.count('+'))
if '--check' in sys.argv:
    R=collections.defaultdict(list)
    for i,c in enumerate(K):
        v,s=limit(c,Q[i],i);k=('國道 ' if N[i][:2]=='M:' else '')+s if v else '未補';R[k].append(v-c[2])
        if v:R['＝兩個以上來源一致' if '+' in s else '＝單一來源'].append(v-c[2]);R['＝全部'].append(v-c[2])
    for k,v in sorted(R.items(),key=lambda x:-len(x[1])):print(k,len(v),'' if k=='未補' else f'正確 {np.mean([x==0 for x in v]):.3f} 補太高 {np.mean([x>0 for x in v]):.3f}')
    raise SystemExit
o=[]
for c in C:
    if c[2]:continue
    v,s=limit(c,main(S,G,TR,c));o.append([c[6],round(c[0],4),round(c[1],4),c[3],v,s])
# 只公布路名的移動式路段
rd=json.load(open(HERE+'/roads.json'));pts=collections.defaultdict(list)
for p in rd['points']:pts[p[3]].append(p)
for i,n in enumerate(rd['names']):
    v=collections.Counter()
    for p in pts[i][::3]:
        r,s=limit([p[0],p[1],0,p[2],'','高雄市',n],main(S,G,TR,[p[0],p[1],0,p[2],'','高雄市',n]))
        if r:v[r]+=1
    l,k=v.most_common(1)[0] if v else (0,0);ok=k>=3 and k/sum(v.values())>=.8
    o.append([rd['city']+n,0,0,None,l if ok else 0,'沿線多數' if ok else '沿線速限不一致' if v else '圖資沒有速限'])
open(HERE+'/limits.json','w').write('[\n'+',\n'.join(json.dumps(x,ensure_ascii=False) for x in o)+'\n]\n')
print('補上',sum(x[4]>0 for x in o),'待確認',sum(not x[4] for x in o))
T=collections.defaultdict(collections.Counter);kd={(c[6],round(c[0],4),round(c[1],4),c[3]):c[8] for c in C}
for x in o:T[kd.get((x[0],x[1],x[2],x[3]),'路段')][x[5].split('：')[0] if not x[4] else x[5]]+=1
for k,v in T.items():print(k,v.most_common(12))
