"""國道警察局各隊取締點（只有里程）換算成座標
用法: python3 freeway_mobile.py segment.parquet ../cameras.json freeway_mobile.txt ../freeway.json
沿國道路線量距離，以官方固定測速桿的里程分段校正；同時逐支抽掉測速桿驗證誤差"""
import pyarrow.parquet as pq,pyarrow.compute as pc,shapely,json,re,sys,math,heapq,collections as C
SEG,CAM,TXT,OUT=sys.argv[1:5];K=111195;kx=K*math.cos(math.radians(23.9))
CN=dict(zip('一二三四五六七八九十',range(1,11)))
xy=lambda la,lo:(lo*kx,la*K)
R=pq.read_table(SEG,columns=['names','routes','geometry','class'],filters=pc.field('class').isin(['motorway','trunk','primary','secondary','tertiary'])&(pc.field('bbox','xmin')>120)&(pc.field('bbox','xmin')<122.1)&(pc.field('bbox','ymax')<25.4)).to_pylist()
G=C.defaultdict(list)
for x in R:
    n=(x['names'] or {}).get('primary') or '';g=None
    ks={('2己' if r['ref']=='2己' else r['ref']) for r in x['routes'] or () if r['ref'] and (r['network']=='TW:freeway' or r['ref']=='2己')}
    if '汐止五股高架' in n or '五股楊梅高架' in n:ks={'高'}
    if ks:
        g=list(shapely.transform(shapely.from_wkb(x['geometry']),lambda a:a*[kx,K]).coords)
        for k in ks:G[k].append(g)
def path(k,a,b):
    """a 到 b 附近的最短路，順著車行方向（資料的線段方向就是車行方向）"""
    adj=C.defaultdict(list);f=lambda p:(round(p[0]),round(p[1]))
    for g in G[k]:
        L=shapely.LineString(g).length;adj[f(g[0])].append((f(g[-1]),L,g));adj[f(g[-1])]
        if k=='2己':adj[f(g[-1])].append((f(g[0]),L*1.5,g[::-1]))
    N=list(adj);T=shapely.STRtree([shapely.Point(p) for p in N])
    for i,p in enumerate(N):
        for j in T.query(shapely.Point(p).buffer(90)):
            if i!=j:d=math.dist(p,N[j]);adj[p].append((N[j],d*8+30,[p,N[j]]))
    s0={f(g[0]) for g in G[k]};e0={f(g[-1]) for g in G[k]} # 圖資缺漏的路段用直線接起來
    for p in e0-s0:
        for q in s0-e0:
            if 90<math.dist(p,q)<3000:adj[p].append((q,math.dist(p,q)*5,[p,q]))
    r=1500 if k=='高' else 120
    D={p:3*math.dist(p,a) for p in N if math.dist(p,a)<r};P={};H=[(d,p) for p,d in D.items()];heapq.heapify(H);ends={p:3*math.dist(p,b) for p in N if math.dist(p,b)<r}
    while H:
        d,u=heapq.heappop(H)
        if d>D[u]:continue
        for v,w,g in adj[u]:
            if d+w<D.get(v,9e9):D[v]=d+w;P[v]=(u,g);heapq.heappush(H,(d+w,v))
    ends={p:w+D[p] for p,w in ends.items() if p in P}
    if not ends:return None
    e=min(ends,key=ends.get);o=[];u=e
    while u in P:u,g=P[u];o=g[:-1]+o
    return shapely.LineString(o+[e])
cams=json.load(open(CAM,encoding='utf-8'));A=C.defaultdict(list)
for c in cams:
    m=re.match(r'國道(.)(甲?)號?(?:(..高架))?([東西南北])向([\d.]+)公里',c[6]) or re.match(r'(台)2己線()()(北)向([\d.]+)公里',c[6])
    if m and c[8]=='f':A['2己' if m[1]=='台' else '高' if m[3] else f'{CN[m[1]]}{m[2]}'].append((m[4],float(m[5]),c[0],c[1]))
# 起訖點（0K 端、末端）
END={'1':((25.1231,121.7359),(22.5775,120.3168)),'高':((25.0675,121.6300),(24.9004,121.1513)),'2':((25.0659,121.2177),(24.9423,121.3241)),'3':((25.1397,121.7147),(22.4414,120.4976)),'3甲':((25.0170,121.5490),(25.0020,121.6000)),
 '4':((24.3053,120.5944),(24.2032,120.7164)),'5':((25.0353,121.6232),(24.6241,121.8099)),'8':((23.0804,120.1953),(23.0613,120.3319)),'10':((22.6802,120.3116),(22.8684,120.4943)),'2己':((25.1490,121.7464),(25.1397,121.7147))}
FWD='南東';cache={};out=[]
def model(k,d,skip=None):
    if (k,d) not in cache:
        a,b=(xy(*p) for p in END[k]);up=d in FWD
        cache[k,d]=path(k,*((a,b) if up else (b,a)))
    L=cache[k,d]
    if L is None:return None
    s=1 if d in FWD else -1;pt=[]
    for D,km,la,lo in A[k]:
        p=shapely.Point(xy(la,lo))
        if (D,km)!=skip and L.distance(p)<150:pt.append((km,L.project(p)))
    pt=sorted(set(pt));q=[]
    for km,v in pt: # 里程標示與路線明顯不合的測速桿不用
        if all(abs(s*(v-v2)-(km-m2)*1000)<max(250,abs(km-m2)*25) for m2,v2 in q[-1:]) and (not q or km>q[-1][0]):q.append((km,v))
    def f(km):
        if not q:return None if k!='2己' else km*1000 if s>0 else L.length-km*1000
        lo=[x for x in q if x[0]<=km];hi=[x for x in q if x[0]>km]
        if lo and hi:(a,u),(b,w)=lo[-1],hi[0];return u+(w-u)*(km-a)/(b-a)
        a,u=(lo or hi)[-1 if lo else 0];return u+s*(km-a)*1000
    return L,f,q
if __name__=='__main__':
    E=[]
    for k in A:
        for D,km,la,lo in A[k]:
            if k not in END:continue
            m=model(k,D,(D,km))
            if m and m[1](km) is not None:
                p=m[0].interpolate(m[1](km));E.append((round(math.dist((p.x,p.y),xy(la,lo))),k,D,km,round(m[0].distance(shapely.Point(xy(la,lo))))))
    E.sort();n=len(E);print('驗證',n,'中位',E[n//2][0],'九成',E[int(n*.9)][0],'最差',E[-12:])
    NM={**{str(i):f'國道{c}號' for c,i in CN.items()},'高':'國道一號汐五高架','3甲':'國道三甲','2己':'台2己線'}
    for l in open(TXT,encoding='utf-8'):
        if not l.strip() or l[0]=='#':continue
        k,d,ks=l.strip().split('|');m=model(k,d)
        if not m:print('✗ 無路線',k,d);continue
        L,f,q=m;print(k,d,round(L.length),'校正點',len(q),end=' ; ')
        for km in map(float,ks.split()):
            v=f(km)
            if v is None or not 0<=v<=L.length:print('✗',k,d,km,v);continue
            p,a,b=(L.interpolate(max(0,min(L.length,v+t))) for t in(0,-60,60));h=round(math.degrees(math.atan2(b.x-a.x,b.y-a.y)))%360
            out.append([round(p.y/K,6),round(p.x/kx,6),0,h,'可能有移動式測速','國道',f'{NM[k]}{d}向{km:g}公里','','m','s'])
    json.dump(out,open(OUT,'w'),ensure_ascii=False,separators=(',',':'));print('\n輸出',len(out))
