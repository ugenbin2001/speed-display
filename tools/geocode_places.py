"""沒有座標的科技執法地點：用兩條路的交會處定位
用法: python3 geocode_places.py segment.parquet address.parquet places.txt ../geocoded.json [cameras.json]
places.txt 每列: 縣市|行政區|路A|路B|速限|方向|類型|項目|顯示地址   （路名開頭 @ 代表省道編號；路A 寫成 =緯度,經度 代表人工判讀的位置）
給 cameras.json 時只做驗證：拿已有座標的測速點比對誤差"""
import pyarrow.parquet as pq,shapely,json,re,sys,math,unicodedata,collections as C
from shapely.ops import unary_union,nearest_points
SEG,ADR,PL,OUT=sys.argv[1:5];K=111195;CN='零一二三四五六七八九十'
def norm(s):
    s=unicodedata.normalize('NFKC',s).replace('台','臺').replace(' ','')
    return re.sub(r'(\d+)段',lambda m:CN[int(m[1])]+'段' if int(m[1])<=10 else m[0],s)
S=pq.read_table(SEG,columns=['names','routes','geometry','class']).to_pylist();A=pq.read_table(ADR).to_pylist()
la0=(A[0]['bbox']['ymin']);kx=K*math.cos(math.radians(la0));by=C.defaultdict(list)
for x in S:
    if x['class'] in('footway','path','steps','cycleway','pedestrian','track'):continue
    g=None
    for n in {norm((x['names'] or {}).get('primary') or '')}|{'@'+norm(r['ref']) for r in x['routes'] or () if r['ref'] and r['network'] and 'provincial' in r['network']}:
        if not n:continue
        g=g or shapely.transform(shapely.from_wkb(x['geometry']),lambda a:a*[kx,K]);by[n].append(g)
        b=re.sub('[一二三四五六七八九十]段$','',n)
        if b!=n:by[b].append(g)
area=C.defaultdict(set)
for x in A:
    l=x['address_levels']
    if l and len(l)>1:
        b=x['bbox'];c=(int(b['xmin']*100),int(b['ymin']*100))
        for u in(-1,0,1):
            for v in(-1,0,1):area[norm(l[0]['value']),norm(l[1]['value'])].add((c[0]+u,c[1]+v))
def roads(n,key):
    s=area[key]
    def ok(g):
        p=g.interpolate(.5,normalized=True);return (int(p.x/kx*100),int(p.y/K*100)) in s
    return [g for g in by.get(n,[]) if ok(g)]
def locate(city,d,a,b):
    """回傳所有交會處（250 公尺內合併）、兩路距離、道路方向"""
    ga,gb=roads(a,(city,d)),roads(b,(city,d))
    if not ga or not gb:return [],None,('查無 '+(a if not ga else b)),None
    A,B=unary_union(ga),unary_union(gb);e=A.distance(B)
    if e>120:return [],None,f'兩路相距{e:.0f}',None
    X=A.buffer(max(20,e/2+5)).intersection(B.buffer(max(20,e/2+5)));cl=[]
    for g in getattr(X,'geoms',[X]):
        if not g.is_empty:
            for w in cl:
                if w[0].distance(g)<150:w.append(g);break
            else:cl.append([g])
    P=[nearest_points(A,unary_union(w).centroid)[0] for w in cl]
    return P,A,'',e
def bearing(A,p):
    l=min(getattr(A,'geoms',[A]),key=lambda g:g.distance(p));t=l.project(p);a,b=l.interpolate(max(0,t-25)),l.interpolate(min(l.length,t+25))
    return math.degrees(math.atan2(b.x-a.x,b.y-a.y))%360
df=lambda a,b:abs((a-b+540)%360-180)
if len(sys.argv)>5:
    E=[];R=re.compile('[一-鿿]+?(?:大道|路|街)(?:[一二三四五六七八九十]段)?')
    ds={k for k in area}
    for c in json.load(open(sys.argv[5])):
        if c[8]!='f' or not any(k[0]==c[5] for k in ds):continue
        t=re.sub(r'\(.*?\)','',norm(c[6]));k=[k for k in ds if k[0]==c[5] and (int(c[1]*100),int(c[0]*100)) in area[k]]
        t=re.sub('^.*?(縣|市(?!道))','',t);t=re.sub('^.{1,3}?[區鄉鎮市]','',t);n=[m[0] for m in (R.match(z) for z in re.split('[與、-]',t)) if m]
        if len(n)<2 or not k:continue
        L=[p for q in k for p in locate(*q,*n[:2])[0]]
        if L:E.append((round(min(p.distance(shapely.Point(c[1]*kx,c[0]*K)) for p in L)),c[6]))
    E.sort();print('驗證',len(E),'中位',E[len(E)//2][0],'九成',E[int(len(E)*.9)][0],'最差',E[-4:]);sys.exit()
out=[];DEG={'北向':0,'東向':90,'南向':180,'西向':270}
for l in open(PL,encoding='utf-8'):
    if not l.strip() or l[0]=='#':continue
    city,d,a,b,lim,dr,t,kind,ad=l.strip().split('|')
    if a[0]=='=':out.append([*map(float,a[1:].split(',')),int(lim),None,kind,city,ad,dr,t]);continue
    P,A,why,e=locate(city,d,norm(a),norm(b))
    if len(P)!=1:print('✗',ad,why or [(round(p.y/K,5),round(p.x/kx,5)) for p in P]);continue
    p=P[0];h=None
    if dr in DEG:q=bearing(A,p);h=round(min((q,(q+180)%360),key=lambda x:df(x,DEG[dr])))%360
    out.append([round(p.y/K,6),round(p.x/kx,6),int(lim),h,kind,city,ad,dr,t])
json.dump(out,open(OUT,'w'),ensure_ascii=False,separators=(',',':'));print('定位',len(out))
