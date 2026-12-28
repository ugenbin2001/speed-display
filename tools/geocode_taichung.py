import pyarrow.parquet as pq,shapely,re,json,csv,math,collections as C,unicodedata,sys
from shapely.ops import unary_union,nearest_points
from shapely import STRtree
# 用法: python3 geocode_taichung.py 移動式清單.csv ../cameras.json ../extra.json
# 先執行 fetch_overture.py 取得 segment.parquet 與 address.parquet
F,CAMS,OUT=sys.argv[1:4]
KX=111195*math.cos(math.radians(24.2));KY=111195
CN='零一二三四五六七八九十'
def norm(s):
    s=unicodedata.normalize('NFKC',s).replace('台','臺').replace(' ','')
    return re.sub(r'(\d+)段',lambda m:CN[int(m[1])]+'段',s)
roads=C.defaultdict(list)
for x in pq.read_table('segment.parquet',columns=['names','geometry','class']).to_pylist():
    if x['names'] and x['names']['primary']:
        g=shapely.transform(shapely.from_wkb(x['geometry']),lambda a:a*[KX,KY])
        roads[norm(x['names']['primary'])].append(g)
addr=C.defaultdict(list);dist=C.defaultdict(list)
for x in pq.read_table('address.parquet').to_pylist():
    l=x['address_levels']
    if not l or l[0]['value']!='臺中市' or not x['street'] or not x['number']:continue
    b=x['bbox'];p=((b['xmin']+b['xmax'])/2*KX,(b['ymin']+b['ymax'])/2*KY)
    m=re.match(r'(\d+)(?:[-之](\d+))?',norm(x['number']))
    st=norm(x['street'])
    if m:addr[l[1]['value'],st].append((int(m[1]),int(m[2] or 0),p))
    dist[l[1]['value']].append(p)
hull={k:shapely.concave_hull(shapely.MultiPoint(v[::max(1,len(v)//4000)]),.2).buffer(700) for k,v in dist.items()}
R='[一-鿿]+?(?:大道|路|街)(?:東|西)?(?:[一二三四五六七八九十]段)?(?:\\d+巷(?:\\d+弄)?)?(?!口)|[一-鿿]+?(?:大道|路|街)(?:[一二三四五六七八九十]段)?'
def geom(name,D):
    """同名道路；沒寫段就取全部段，並限制在該行政區附近"""
    L=[]
    for k,v in roads.items():
        if k==name or (not name.endswith('段') and re.fullmatch(re.escape(name)+'[一二三四五六七八九十]段',k)):L+=v
    L=[g for g in L if g.intersects(hull[D])]
    return unary_union(L) if L else None
def names(s):
    """拆出路名，依序"""
    s=re.sub(r'\([^)]*\)','',s);out=[]
    for part in re.split('[近與、/過]|及',s):
        part=re.sub('^(口|旁)','',part)
        for m in re.finditer(r'[一-鿿]+?(?:大道|路|街)(?:[一二三四五六七八九十]段)?(?:\d+巷)?',part):
            n=m[0]
            if re.search('路燈|道路|路段',n) :continue
            out.append(n)
    return out
def number(s):
    m=re.search(r'(?:路|街|道|段)(?:(\d+)巷)?(\d+)(?:之(\d+))?(?:至\d+(?:之\d+)?)?號(?!對面電桿X)',s.replace('號到','號'))
    return m and (m[1],int(m[2]),int(m[3] or 0))
def find_no(D,road,n):
    for DD in [D]+[d for d,_ in addr if d!=D]:
        c=addr.get((DD,road))
        if not c:continue
        ex=[p for a,b,p in c if a==n[1] and b==n[2]] or [p for a,b,p in c if a==n[1]]
        if ex:return ex[0],'門牌'
        if DD!=D:continue
        # 門牌不存在：用同側相鄰門牌內插，差距太大就放棄
        s=[(a,p) for a,b,p in c if a%2==n[1]%2]
        lo=max((x for x in s if x[0]<n[1]),default=None);hi=min((x for x in s if x[0]>n[1]),default=None)
        if lo and hi and math.dist(lo[1],hi[1])<250:
            t=(n[1]-lo[0])/(hi[0]-lo[0]);return tuple(u+(v-u)*t for u,v in zip(lo[1],hi[1])),'內插'
    return None
def tangent(g,p):
    best=min(getattr(g,'geoms',[g]),key=lambda l:l.distance(p));d=best.project(p)
    a,b=best.interpolate(max(0,d-25)),best.interpolate(min(best.length,d+25))
    return math.degrees(math.atan2(b.x-a.x,b.y-a.y))%360
NOM={'北':0,'東':90,'南':180,'西':270}
def direction(t):
    if re.search('雙向|全行向|南北向|東、西|東西',t):return None
    m=re.search('([東西南北])[往向]([東西南北])$',t.replace('快車道',''))
    if m:return NOM[m[2]] 
    m=re.fullmatch('(南下|北上|往[東西南北])(車道)?',t)
    return {'南下':180,'北上':0,'往東':90,'往西':270,'往南':180,'往北':0}[m[1]] if m else -1
def locate(place,D):
    s=re.sub(r'[(][^)]*(?:限速|車道)[^)]*[)]','',norm(place));s=re.sub('^.*?區(?=.{2,}[路街道])','',s)
    s=s.replace('建國北二段','建國北路二段');nm=names(s);n=number(s);res=None;why=''
    if re.search(r'公里|K處|\.\d[Kk]|\d處|\d[Kk]',s):return None,'里程'
    if not nm:return None,'沒有路名'
    lane=re.match(r'(.+?(?:路|街|道|段))(\d+巷)$',nm[0]);main=lane[1] if lane else nm[0]
    g=geom(main,D)
    if g is None:return None,'查無道路 '+main
    if n:
        f=find_no(D,main+(n[0]+'巷' if n[0] else ''),n)
        if f:res=(shapely.Point(f[0]),f[1])
        else:why='查無門牌'
    others=([nm[0]] if lane and not n else [])+nm[1:]
    if not res and others and '至' not in s:
        h=geom(others[0],D)
        if h is None:why='查無路口道路 '+others[0]
        else:
            dd=g.distance(h)
            if dd<60:
                x=g.buffer(max(dd,1)+15).intersection(h);sz=max(x.bounds[2]-x.bounds[0],x.bounds[3]-x.bounds[1])
                if sz<200:res=(x.centroid,'路口')
                else:why=f'路口不只一處 {sz:.0f}'
            else:why=f'兩路沒有交會 {dd:.0f}'
    if not res:return None,why or '描述不足'
    dd=g.distance(res[0])
    if dd>90:return None,f'離道路太遠 {dd:.0f}'
    return (g,*res),''
rows=list(csv.reader(open(F,encoding='utf-8-sig')))[1:]
out=[];bad=[];st=C.Counter()
for r in rows:
    i,_,D,place,dt,sp=r[:6];res,why=locate(place,D)
    if not res:bad.append((i,D,place,why or '描述不足'));st['x '+(why or '描述不足').split()[0]]+=1;continue
    g,p,how=res;p=nearest_points(g,p)[0];h=tangent(g,p);w=direction(dt.strip())
    if w is None or w==-1:hd=None
    else:
        a=min((h,(h+180)%360),key=lambda a:abs((a-w+540)%360-180));e=abs((a-w+540)%360-180);hd=round(a) if e<=60 else None
        if hd is None:st['方向不明確']+=1
    st[how]+=1;out.append((i,D,place,dt,sp,round(p.y/KY,6),round(p.x/KX,6),hd,how))
if __name__=='__main__':
    res=[]
    for i,D,place,dt,sp,la,lo,hd,how in out:
        slow='慢車道' in place and '快' not in place and '/' not in sp
        n=re.match(r'\d+',sp);lim=int(n[0]) if n and int(n[0])<=110 else 0
        kind=f'移動式測速，慢車道限速 {lim}' if slow else '可能有移動式測速'
        res.append([la,lo,0 if slow else lim,hd,kind,'臺中市',D+re.sub(r'[(][^)]*限速[^)]*[)]','',unicodedata.normalize('NFKC',place)),dt.strip(),'m'])
    # 固定測速照相：官方座標離地址寫的兩條路都很遠時，在路口補一個點
    n=0
    for c in json.load(open(CAMS)):
        if c[5]!='臺中市' or c[8]!='f' or c[4]=='區間測速':continue
        m=re.search(r'(.{1,2}區)',c[6]);D=m and m[1]
        if D not in hull:continue
        q,_=locate(c[6],D)
        if not q or q[2]!='路口':continue
        P=shapely.Point(c[1]*KX,c[0]*KY);nm=names(re.sub('^.*?區','',norm(c[6])))[:2]
        gs=[geom(x,D) for x in nm]
        if len(gs)<2 or None in gs or min(g.distance(P) for g in gs)<130 or q[1].distance(P)<250:continue
        p=nearest_points(q[0],q[1])[0];n+=1;print('補點',round(q[1].distance(P)),'公尺',c[6],c[2],c[3],c[7])
        res.append([round(p.y/KY,6),round(p.x/KX,6),*c[2:]])
    json.dump(res,open(OUT,'w'),ensure_ascii=False,separators=(',',':'))
    print('移動式',len(out),'補點',n,'未定位',len(bad),dict(st),'慢車道',sum('慢車道' in x[4] for x in res),'無方向',sum(x[3] is None for x in res),'無速限',sum(not x[2] for x in res))
