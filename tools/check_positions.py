# 用法: 在有 segment.parquet、address.parquet 的資料夾執行，參數是專案路徑（fetch_overture.py 的範圍改成全臺灣）
# 對照地址檢查測速點座標，輸出 fixes.json
import pyarrow.parquet as pq,pyarrow.compute as pc,pyarrow as pa,numpy as np,shapely,re,json,math,collections as C,unicodedata,sys,pickle
from shapely.ops import unary_union,nearest_points
CN='零一二三四五六七八九十'
def norm(s):
    s=unicodedata.normalize('NFKC',s).replace('台','臺').replace(' ','')
    return re.sub(r'(\d+)段',lambda m:CN[int(m[1])]+'段' if int(m[1])<=10 else m[0],s)
def kx(la):return 111195*math.cos(math.radians(la))
K=111195
cams=[(i,c) for i,c in enumerate(json.load(open(sys.argv[1]+'/cameras.json'))) if c[8] in 'fp' and c[4]!='區間測速']
extra={(e[0],e[1]) for e in json.load(open(sys.argv[1]+'/extra.json'))}
cams=[(i,c) for i,c in cams if (c[0],c[1]) not in extra]
NR=re.compile(r'[一-鿿]+?(?:大道|路|街)(?:[一二三四五六七八九十]段)?')
def clean(s,city,ds):
    s=re.sub(r'\(.*?\)','',norm(s)).replace(norm(city),'')
    d=next((x for x in ds if s.startswith(x) or x in s[:6]),None)
    if d:s=s.split(d,1)[1]
    return d,s
# 門牌
A=pq.read_table('address.parquet')
lv=pc.list_element(A['address_levels'],0);city=pc.struct_field(lv,'value').combine_chunks().dictionary_encode()
st=A['street'].combine_chunks().dictionary_encode()
x=(np.array(A['bbox'].combine_chunks().field('xmin'))+np.array(A['bbox'].combine_chunks().field('xmax')))/2
y=(np.array(A['bbox'].combine_chunks().field('ymin'))+np.array(A['bbox'].combine_chunks().field('ymax')))/2
cn=[norm(c or '') for c in city.dictionary.to_pylist()];ci=np.array(pc.fill_null(city.indices,-1))
sn=[norm(s or '') for s in st.dictionary.to_pylist()];si=np.array(pc.fill_null(st.indices,-1))
L2=pc.if_else(pc.greater(pc.list_value_length(A['address_levels']),1),A['address_levels'],None)
ok=np.array(pc.fill_null(pc.greater(pc.list_value_length(A['address_levels']),1),False))
ds_all=C.defaultdict(set);dist=np.full(len(A),-1);
sub=A['address_levels'].filter(pa.array(ok));dv=pc.struct_field(pc.list_element(sub,1),'value').combine_chunks().dictionary_encode()
dn=[norm(d) for d in dv.dictionary.to_pylist()];dist[ok]=np.array(pc.fill_null(dv.indices,-1))
for a,b in np.unique(np.stack([ci[ok],dist[ok]],1),axis=0):ds_all[cn[a]].add(dn[b])
cells=C.defaultdict(set)
for a,b,u,v in np.unique(np.stack([ci,dist,(x*100).astype(int),(y*100).astype(int)],1),axis=0):cells[cn[a]].add((u,v));cells[cn[a],dn[b]].add((u,v))
print('門牌',len(A),{k:len(v) for k,v in ds_all.items()},flush=True)
want=set();wst=set();par={}
for i,c in cams:
    cc=norm(c[5]);d,s=clean(c[6],c[5],sorted(ds_all.get(cc,()),key=len,reverse=True))
    nm=[];[nm.append(m[0]) for part in re.split('[近與、和及/過]',s) for m in NR.finditer(re.sub('^(口|旁)','',part)) if m[0] not in nm]
    m=re.search(r'(?:路|街|道|段)(\d+)(?:[之-](\d+))?(?:[~至-]\d+)?號',s)
    if m and nm and (st_:=s[:m.start(1)]) not in nm:
        nm=[st_]+nm
    par[i]=(cc,d,s,nm,(int(m[1]),int(m[2] or 0)) if m else None);want|=set(nm)
S=pq.read_table('segment.parquet',columns=['subtype','names','routes','geometry','bbox','class'])
pn=pc.struct_field(S['names'],'primary').to_pylist();rt=S['routes'].to_pylist();geo=S['geometry']
roads=C.defaultdict(list);routes=C.defaultdict(list)
for j,n in enumerate(pn):
    if n:
        n=norm(n);b=re.sub('[一二三四五六七八九十]段$','',n)
        for k in {n,b}:
            if k in want:roads[k].append(j)
    for r in rt[j] or ():
        if r['ref'] and r['network'] in('TW:freeway','TW:provincial','TW:expressway','TW:express','TW:Provincial'):routes['freeway' if 'freeway' in r['network'] else 'provincial',norm(r['ref'])].append(j)
# 國道編號備援：以名稱
for j,n in enumerate(pn):
    if n and (m:=re.match('國道([一二三四五六八十]+)號',n)):routes['freeway',str(CN.index(m[1]) if m[1] in CN else 0)].append(j)
gc={}
def G(j):
    if j not in gc:gc[j]=shapely.from_wkb(geo[j].as_py())
    return gc[j]
def local(g,la,lo):return shapely.transform(g,lambda a:(a-[lo,la])*[kx(la),K])
def inarea(j,key):
    p=G(j).interpolate(.5,normalized=True);u,v=int(p.x*100),int(p.y*100);s=cells.get(key,())
    return any((u+a,v+b) in s for a in(-1,0,1) for b in(-1,0,1))
res=[]
def near(js,la,lo):
    """官方點到這條路的距離（公尺）"""
    t=[local(G(j),la,lo).distance(shapely.Point(0,0)) for j in js if abs(G(j).bounds[0]-lo)<.08 and abs(G(j).bounds[1]-la)<.08]
    return min(t,default=9e4)
# 門牌查詢
need=C.defaultdict(list);ks={p[3][0] for p in par.values() if p[4] and p[3]}
sel=np.isin(si,[k for k,s in enumerate(sn) if s in ks]);nums=A['number'].filter(pa.array(sel)).to_pylist()
for q,t in zip(np.nonzero(sel)[0],nums):
    m=re.match(r'(\d+)(?:[-之](\d+))?',norm(t or ''))
    if m:need[cn[ci[q]],sn[si[q]],int(m[1])].append((int(m[2] or 0),y[q],x[q],dn[dist[q]]))
def mt(a,b,c,d):return math.hypot((c-a)*K,(d-b)*kx((a+c)/2))
stat=C.Counter()
for i,c in cams:
    cc,d,s,nm,no=par[i];la,lo=c[:2];full=norm(c[6])
    if no and nm:
        a=need.get((cc,nm[0],no[0]),[]);a=[t for t in a if not d or t[3]==d] or a
        a=[t for t in a if t[0]==no[1]] or a
        if a:
            dd=min(mt(la,lo,t[1],t[2]) for t in a)
            spread=max(mt(a[0][1],a[0][2],t[1],t[2]) for t in a);r=near([j for j in roads.get(nm[0],[])],la,lo)
            stat['門牌']+=1
            if dd>250:res.append(('門牌',i,round(dd),round(r),len(a),round(spread),a[0][1],a[0][2]))
            continue
    if len(nm)>1 and not no:
        key=(cc,d) if d else cc;ja,jb=[[j for j in roads.get(n,[]) if inarea(j,key)] for n in nm[:2]]
        if ja and jb:
            stat['路口']+=1;da,db=near(ja,la,lo),near(jb,la,lo)
            if max(da,db)<200:continue
            ref=(G(ja[0]).bounds[1],G(ja[0]).bounds[0]);ga,gb=[unary_union([local(G(j),*ref) for j in v]) for v in(ja,jb)]
            X=ga.buffer(20).intersection(gb.buffer(20));cl=[]
            for g in getattr(X,'geoms',[X]):
                if not g.is_empty:
                    z=g.centroid
                    if all(z.distance(w)>250 for w in cl):cl.append(z)
            P=shapely.Point((lo-ref[1])*kx(ref[0]),(la-ref[0])*K);cl.sort(key=lambda z:z.distance(P))
            cc2=[(round(z.distance(P)),ref[0]+z.y/K,ref[1]+z.x/kx(ref[0])) for z in cl]
            res.append(('路口',i,round(da),round(db),len(cl),cc2[0][0] if cl else None,*(cc2[0][1:] if cl else (None,None))));continue
    stat['其他' if not re.search(r'公里|[Kk]',full) else '里程']+=1
print(stat)
# 里程
RT=C.defaultdict(list)
for i,c in cams:
    s=norm(c[6]);m=re.search(r'國道([一二三四五六八十])號|國道(三甲)|臺(\d+[甲乙丙丁戊己]?)(?:已|己)?線',s);k=re.search(r'(\d+(?:\.\d+)?)(?:公里|[Kk])(?:處)?(?:\+?(\d{1,3})(?=公尺|[MmＭ處]|\D|$))?',s)
    if not m or not k:continue
    r=('freeway','3甲' if m[2] else str(CN.index(m[1]))) if m[1] or m[2] else ('provincial',m[3]+('己' if re.search('線',s) and '已線' in s else ''))
    km=float(k[1])+(int(k[2] or 0)/1000 if '+' in s else 0);RT[r].append((km,i,c))
import networkx as nx
from scipy.spatial import cKDTree
def between(js,p,q,f):
    """沿道路從 p 走到 q，取比例 f 的位置"""
    la0,lo0=p;box=(min(p[1],q[1])-.05,min(p[0],q[0])-.05,max(p[1],q[1])+.05,max(p[0],q[0])+.05)
    g=nx.Graph();N={}
    for j in set(js):
        b=G(j).bounds
        if b[0]>box[2] or b[2]<box[0] or b[1]>box[3] or b[3]<box[1]:continue
        cs=[((x-lo0)*kx(la0),(y-la0)*K) for x,y in shapely.segmentize(G(j),.0005).coords];ks=[(round(x),round(y)) for x,y in cs]
        for a,b in zip(ks,ks[1:]):
            if a!=b:g.add_edge(a,b,w=math.dist(a,b))
    if not g:return None
    P=list(g);T=cKDTree(P)
    for a,b in T.query_pairs(60):
        if not g.has_edge(P[a],P[b]):g.add_edge(P[a],P[b],w=math.dist(P[a],P[b])*1.5+5)
    e=[T.query(((x[1]-lo0)*kx(la0),(x[0]-la0)*K)) for x in (p,q)]
    if max(t[0] for t in e)>200:return None
    try:w=nx.shortest_path(g,P[e[0][1]],P[e[1][1]],weight='w')
    except nx.NetworkXNoPath:return None
    L=sum(math.dist(a,b) for a,b in zip(w,w[1:]));d=L*f
    for a,b in zip(w,w[1:]):
        m=math.dist(a,b)
        if d<=m:break
        d-=m
    t=d/m if m else 0;x,y=a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t
    return L,la0+y/K,lo0+x/kx(la0)
kmtest=[]
for r,v in RT.items():
    js=routes.get(r,[]);v=[t for t in v if '匝道' not in t[2][6]];v.sort(key=lambda t:t[0]);alive=list(v);badk=[]
    while 1:
        cnt=[sum(mt(*a[2][:2],*b[2][:2])>abs(a[0]-b[0])*1000*1.06+500 for b in alive) for a in alive]
        if not cnt or max(cnt)==0:break
        t=alive.pop(cnt.index(max(cnt)));badk.append((t,f'矛盾{max(cnt)}/{len(v)}'))
    for t in list(alive):
        dd=near(js,*t[2][:2]) if js else 0
        if dd>150:alive.remove(t);badk.append((t,f'離路線{dd:.0f}'))
    def interp(t,pool):
        lo=[a for a in pool if a[0]<=t[0]-.05];hi=[a for a in pool if a[0]>=t[0]+.05]
        if not lo or not hi or hi[0][0]-lo[-1][0]>45:return None
        A,B=lo[-1],hi[0];z=between(js,A[2][:2],B[2][:2],(t[0]-A[0])/(B[0]-A[0]))
        return z and (abs(z[0]/1000/(B[0]-A[0])-1)<.06 or abs(z[0]/1000-(B[0]-A[0]))<.3) and (z[1],z[2],A[0],B[0]) or None
    for t,w in badk:
        z=interp(t,alive);res.append(('里程',t[1],r,t[0],w,z and round(mt(z[0],z[1],*t[2][:2])),z))
    if len(alive)>4:
        for t in alive[1:-1][::3]:
            z=interp(t,[a for a in alive if a is not t])
            if z:kmtest.append(mt(z[0],z[1],*t[2][:2]))
kmtest.sort();print('里程檢查',sum(map(len,RT.values())),'路線',len(RT),'缺幾何',[(r,len(RT[r])) for r in RT if r not in routes],'推算法自我驗證',len(kmtest),'中位',round(kmtest[len(kmtest)//2]),'九成',round(kmtest[int(len(kmtest)*.9)]))
D=dict(cams);fix=[];unsure=[];fl=C.Counter()
for q in res:
    c=D[q[1]];txt=norm(c[6]);new=None
    if q[0]=='路口':
        _,i,da,db,n,dd,la,lo=q
        if n==1 and dd>250 and '巷' not in txt and (min(da,db)>130 or max(da,db)>1000 and '近' not in txt):new=(la,lo)
    elif q[0]=='門牌':
        _,i,dd,r,n,sp,la,lo=q
        if sp<300 and r>100 and '公尺' not in txt:new=(la,lo)
    elif q[6] and q[5]>250:dd=q[5];new=q[6][:2]
    elif q[6]:continue
    if new:
        # 正確位置附近已經有同速限的點就不用補
        dup=[x for _,x in cams if x is not c and mt(*new,*x[:2])<150 and x[2]==c[2] and (c[3] is None or x[3] in(None,c[3]))]
        fl[q[0],'重複' if dup else '修正']+=1
        if not dup:fix.append({'address':c[6],'old':c[:2],'new':[round(new[0],6),round(new[1],6)],'move':q[0]=='里程','metres':dd});
        print('修正' if not dup else '已有鄰點',q[0],dd,q[2:5] if q[0]=='里程' else q[2:4],c[:4],'→',fix[-1]['new'] if not dup else '',c[5],c[6],sep='|')
    else:unsure.append((q,c));fl[q[0],'不確定']+=1
json.dump(fix,open('fixes.json','w'),ensure_ascii=False,indent=0);print(fl,len(fix));print('--不確定')
for q,c in unsure:print(q[0],q[2:],c[:4],c[5],c[6],sep='|')
def dms(v):
    d=int(v);t=f'{v-d:.7f}'[2:];return d+int(t[:2])/60+float(t[2:4]+'.'+t[4:])/3600
print('--度分秒')
final=[]
for f in fix:
    f['new']=[float(x) for x in f['new']];z=(dms(f['old'][0]),dms(f['old'][1]));e=mt(*z,*f['new']);
    if e<1500 and f['metres']>3000:print('度分秒吻合',round(e),f['address']);f['new']=[round(z[0],6),round(z[1],6)];f['why']='度分秒誤寫為小數'
    else:f['why']='座標不在地址所寫的位置'
    if f['move']:
        q=next(q for q in res if D[q[1]][6]==f['address'] and q[0]=='里程');n=near(routes[q[2]],*f['old']);m=re.match(r'矛盾(\d+)',q[4])
        print('  里程',f['address'],q[4],'官方點離路線',round(n))
        if n<150 and int(m[1])<3:print('   → 改列不確定');continue
    f['metres']=round(mt(*f['old'],*f['new']));final.append(f)
known={f['address'] for f in final}
print('--單一路名');cnt=C.Counter()
flag={q[1] for q in res}
for i,c in cams:
    cc,d,s,nm,no=par[i]
    if i in flag or not nm:continue
    js=[j for j in roads.get(nm[0],[]) if inarea(j,(cc,d) if d else cc)]
    if not js:cnt['查無道路']+=1;continue
    a=near(js,*c[:2]);cnt['在路上' if a<200 else '偏離']+=1
    if a>=200:
        try:b=near(js,dms(c[0]),dms(c[1]))
        except Exception:b=9e4
        print(round(a),'度分秒後',round(b),c[:4],c[5],c[6],sep='|')
print(cnt)
old=[e for e in json.load(open(sys.argv[1]+'/extra.json')) if e[8]=='f']
for e in old:
    if e[6] not in known:
        c=next(c for _,c in cams if c[6]==e[6]);final.append({'address':e[6],'old':c[:2],'new':e[:2],'move':False,'metres':round(mt(*c[:2],*e[:2])),'why':'座標不在地址所寫的位置'});print('沿用前次',e[6])
json.dump(final,open('fixes.json','w'),ensure_ascii=False,indent=1);print('最後修正',len(final),'其中取代',sum(f['move'] for f in final))
