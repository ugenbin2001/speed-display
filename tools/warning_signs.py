"""省道「前有測速取締」警告牌（資料集 169929）→ 移動式測速可能地點。
牌面依規定設在取締地點前方（一般道路 100–300 公尺、快速道路 300–1000 公尺），把位置沿行車方向往前推 200 / 650 公尺；
前方已有登錄的固定測速點或區間起點就不列。用法: signs.py 169929.csv segment.parquet cameras.json signs.json"""
import csv,re,math,json,sys,collections,shapely,networkx as nx,pyarrow.parquet as pq,pyarrow.compute as pc
from scipy.spatial import cKDTree
from multiprocessing import Pool
K=111195;kx=K*math.cos(math.radians(23.7));EXP=re.compile(r'^(6[1-8]|7[2468]|8[2468])甲?$')
xy=lambda la,lo:(lo*kx,la*K);ll=lambda p:(round(p[1]/K,6),round(p[0]/kx,6))
df=lambda a,b:abs((a-b+540)%360-180)
hd=lambda a,b:math.degrees(math.atan2(b[0]-a[0],b[1]-a[1]))%360
def load(p):
    S=collections.defaultdict(list)
    for r in csv.DictReader(open(p,encoding='utf-8-sig')):
        m=re.match(r'(\d+)K\+?(\d+)',r['起點樁號']);la,lo=float(r['坐標-N-WGS84'] or 0),float(r['坐標-E-WGS84'] or 0)
        if 21<la<26.5 and 119<lo<123:S[r['公路編號'][1:]].append((int(m[1])+int(m[2])/1000,la,lo,r['牌面方向'],r['隸屬縣市'],r['調查日期']))
    return S
def job(a):
    ref,W,geos,cams=a;g=nx.Graph()
    for w in geos:
        cs=[(round(x*kx,1),round(y*K,1)) for x,y in shapely.segmentize(shapely.from_wkb(w),.0002).coords]
        for p,q in zip(cs,cs[1:]):
            if p!=q:g.add_edge(p,q,w=math.dist(p,q))
    st=collections.Counter();out=[]
    if not len(g):return ref,[(la,lo,None,k,0,c,d) for k,la,lo,_,c,d in W],{'無路線':len(W)}
    P=list(g);comp={p:i for i,c in enumerate(nx.connected_components(g)) for p in c};T=cKDTree(P)
    for i,j in T.query_pairs(30):
        if comp[P[i]]!=comp[P[j]]:g.add_edge(P[i],P[j],w=math.dist(P[i],P[j])+2)
    ex=bool(EXP.match(ref));fw=650 if ex else 200;C=[(c,T.query(xy(c[0],c[1]))) for c in cams];C=[(c,P[i]) for c,(d,i) in C if d<45]
    near=collections.defaultdict(list)
    for c,n in C:near[n].append(c)
    U=sorted({(k,la,lo,x) for k,la,lo,w,*_ in W for x in ((1,-1) if w not in('順向','逆向') else (1 if w=='順向' else -1,))});info={(w[0],w[1]):w[4:] for w in W}
    for k,la,lo,sg in U:
        z=xy(la,lo);cand=[(d,P[i]) for d,i in zip(*T.query(z,6)) if d<60]
        if not cand:st['離路線遠']+=1;continue
        # 里程增加的方向：看同路線附近的牌子
        v=[0,0]
        for k2,a2,o2,_ in U:
            dk=k2-k;q=xy(a2,o2);d=math.dist(z,q)
            if .15<abs(dk)<6 and .3*abs(dk)*1000<d<1.15*abs(dk)*1000+60:
                s=(1 if dk>0 else -1)/d/abs(dk);v[0]+=(q[0]-z[0])*s;v[1]+=(q[1]-z[1])*s
        if v==[0,0]:st['判斷不出方向']+=1;out.append((la,lo,None,k,0,*info[k,la]));continue
        up=math.degrees(math.atan2(*v))%360;h=up if sg>0 else (up+180)%360
        best=None
        for _,n in cand[:3]:
            D=nx.single_source_dijkstra_path_length(g,n,cutoff=1400,weight='w')
            pred=[(q,d) for q,d in D.items() if abs(d-60)<25]
            for q,d in pred:
                e=df(hd(n,q),h)
                if best is None or e<best[0]-1:best=(e,n,q)
        if not best or best[0]>70:st['方向不合']+=1;out.append((la,lo,None,k,0,*info[k,la]));continue
        e,n,q=best;h0=hd(n,q)
        # 只往前走：經過 q 的路徑
        F=nx.single_source_dijkstra_path_length(g,n,cutoff=1300,weight='w');H=nx.single_source_dijkstra_path_length(g,q,cutoff=1300,weight='w')
        ah={p:d for p,d in F.items() if p in H and H[p]<d-20 or p==q}
        lim=1200 if ex else 550
        if any(c for p,d in ah.items() if d<lim for c in near.get(p,())) or any(near.get(p) for p,d in F.items() if d<40):st['前方已有固定桿']+=1;continue
        t=[(abs(d-fw),p) for p,d in ah.items()]
        if not t or min(t)[0]>60:st['路線中斷']+=1;continue
        x,p=min(t);b=[r for r,d in ah.items() if 25<ah.get(p,fw)-d<60 and nx.has_path(g,r,p)];b=min(b,key=lambda r:abs(math.dist(r,p)-40),default=n)
        out.append((*ll(p),round(hd(b,p)),k,sg,*info[k,la]));st['移動式']+=1
    return ref,out,dict(st)
if __name__=='__main__':
    S=load(sys.argv[1]);B=json.load(open(sys.argv[3]));C=[c for c in B if c[8]=='f' or c[8]=='p' and c[2]]
    M=[c for c in B if c[8]=='m' and c[9:]!=['s']]  # 警察局已公布的移動式地點
    t=pq.read_table(sys.argv[2],columns=['routes','geometry']);n=pc.greater(pc.fill_null(pc.list_value_length(t['routes']),0),0);t=t.filter(n);R=collections.defaultdict(list)
    for r,w in zip(t['routes'].to_pylist(),t['geometry'].to_pylist()):
        for k in {x['ref'] for x in r if x['ref']}:
            if k in S:R[k].append(w)
    # 路線多的先跑
    J=sorted(((k,S[k],R[k],C) for k in S),key=lambda j:-len(j[1]));tot=collections.Counter();A=[]
    with Pool(4) as p:
        for ref,o,st in p.imap_unordered(job,J,chunksize=1):
            tot.update(st);A+=[(ref,*x) for x in o]
    A.sort(key=lambda x:(x[0],x[4],x[5]));out=[]
    for ref,la,lo,h,k,sg,city,day in A:
        if any(math.hypot((c[0]-la)*K,(c[1]-lo)*kx)<600 for c in M):tot['附近已有移動式地點']+=1;continue
        if h is None and any(math.hypot((c[0]-la)*K,(c[1]-lo)*kx)<500 for c in C):tot['前方已有固定桿']+=1;continue
        if any(abs(x[0]-la)<.004 and math.hypot((x[0]-la)*K,(x[1]-lo)*kx)<350 and (h is None or x[3] is None or df(x[3],h)<60) for x in out):tot['重複']+=1;continue
        out.append([la,lo,0,h,'可能有移動式測速',city,f'台{ref}線{k:.1f}K附近(有測速警告牌)','','m','s'])
    open(sys.argv[4],'w',encoding='utf-8').write('[\n'+',\n'.join(json.dumps(x,ensure_ascii=False) for x in out)+'\n]\n');print(len(out),dict(tot),collections.Counter(x[5] for x in out))
