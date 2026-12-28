# 用全臺道路資料換算測速點方向、標出高架旁的平面測速點，輸出 headings.json 與 decks.json（路徑需依環境調整）
import pyarrow.parquet as pq,pyarrow.compute as pc,pyarrow as pa,numpy as np,shapely,re,json,math,collections as C,unicodedata,sys,pickle
from shapely.ops import unary_union,nearest_points
CN='零一二三四五六七八九十'
def norm(s):
    s=unicodedata.normalize('NFKC',s).replace('台','臺').replace(' ','')
    return re.sub(r'(\d+)段',lambda m:CN[int(m[1])]+'段' if int(m[1])<=10 else m[0],s)
def kx(la):return 111195*math.cos(math.radians(la))
K=111195
cams=[(i,c) for i,c in enumerate(json.load(open('/home/user/speed-display/cameras.json'))) if c[8] in 'fp' and c[4]!='區間測速']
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
        if r['ref'] and r['network'] in('TW:freeway','TW:provincial'):routes[r['network'][3:],norm(r['ref'])].append(j)
# 國道編號備援：以名稱
for j,n in enumerate(pn):
    if n and (m:=re.match('國道([一二三四五六八十]+)號',n)):routes['freeway',str(CN.index(m[1]) if m[1] in CN else 0)].append(j)

LV=json.load
cl=S['class'].to_pylist();bb=S['bbox'].combine_chunks();import numpy as np
X0,X1,Y0,Y1=[np.array(bb.field(k)) for k in('xmin','xmax','ymin','ymax')]
order=np.argsort(Y0);sy=Y0[order];BAD={'footway','path','steps','pedestrian','cycleway','track','sidewalk','crosswalk','bridleway'}
def cand(la,lo,r):
    """r 公尺內的道路"""
    d=r/K;e=r/kx(la);a,b=np.searchsorted(sy,la-.12),np.searchsorted(sy,la+d)
    j=order[a:b];j=j[(Y1[j]>=la-d)&(X0[j]<=lo+e)&(X1[j]>=lo-e)];o=[]
    for q in j:
        if cl[q] in BAD:continue
        g=shapely.transform(shapely.from_wkb(geo[int(q)].as_py()),lambda a:(a-[lo,la])*[kx(la),K]);dd=g.distance(shapely.Point(0,0))
        if dd<=r:o.append((dd,int(q),g))
    return sorted(o,key=lambda t:t[0])
def tan(g):
    p=shapely.Point(0,0);d=g.project(p);a,b=g.interpolate(max(0,d-20)),g.interpolate(min(g.length,d+20))
    return math.degrees(math.atan2(b.x-a.x,b.y-a.y))%360
df=lambda a,b:abs((a-b+540)%360-180)

from multiprocessing import Pool
import os
from collections import defaultdict
allc=json.load(open('/tmp/claude-0/s/219025172893/scratchpad/cams_before3.json'))
HW=lambda j:cl[j] in('motorway','trunk') and not(pn[j] and re.search('路(.段)?$|街$|大道(.段)?$|巷$|公路$',pn[j]) and not re.search('高速|快速',pn[j])) and (any(re.search('freeway|express|快速',r['network'] or '') for r in rt[j] or ()) or bool(pn[j] and re.search('高速公路$|高速道路$|快速公路|快速道路',pn[j]) and cl[j] in('motorway','trunk')))
hw=np.array([HW(j) for j in range(len(pn))])
def pick(i,c):
    L=cand(c[0],c[1],60);full=norm(c[6]);nm=set(par[i][3]) if i in par else set()
    up=bool(re.search(r'國道[一二三四五六八十]|快速?[公道]路|高架|臺(?:6[124568]|7[2468]|8[2468])甲?線',full)) and '平面' not in full and '慢車道' not in full
    pref=[t for t in L if pn[t[1]] and any(norm(pn[t[1]]).startswith(n) for n in nm)]
    m=re.search(r'臺(\d+[甲乙丙丁戊己]?)線',full)
    if up:pref=[t for t in L if hw[t[1]]] or pref
    elif m and not pref:pref=[t for t in L if any(r['ref'] and norm(r['ref'])==m[1] for r in rt[t[1]] or ())]
    use=pref or [t for t in L if cl[t[1]] not in('service','residential','living_street') and not hw[t[1]]] or L
    if not use:return None,c[3],up,bool(L)
    use=[t for t in use if t[0]<use[0][0]+25];h=c[3]
    if h is None:q=use[0]
    else:
        e,d,j,g=min(((min(df(tan(g),h),df(tan(g)+180,h)),d,j,g) for d,j,g in use),key=lambda t:t[:3]);q=(d,j,g);a=tan(g)
        h=round(a if df(a,h)<=90 else a+180)%360 if e<=45 or e<=60 and pref else None
    return q,h,up,any(hw[t[1]] for t in L)
def walk(q,la,lo,h,back=900,fwd=60):
    """沿道路往回走，產生開過來的路徑"""
    d,j,g=q;a=tan(g);p=g.project(shapely.Point(0,0));cs=list(g.coords)
    if df(a,h)>90:g=g.reverse();p=g.length-p
    pts=[(x,y) for x,y in g.coords if g.project(shapely.Point(x,y))<p-.5]+[g.interpolate(p).coords[0]];name=pn[j];seen={j};L=p
    E=fwd and [g.interpolate(min(g.length,p+fwd)).coords[0]]
    while L<back:
        x,y=pts[0];x2,y2=pts[1] if len(pts)>1 else E[0];hh=math.degrees(math.atan2(x2-x,y2-y))
        LA,LO=la+y/K,lo+x/kx(la);best=None
        for dd,k,_ in cand(LA,LO,2):
            if k in seen or cl[k] in('service','unknown'):continue
            G2=shapely.transform(shapely.from_wkb(geo[k].as_py()),lambda a:(a-[lo,la])*[kx(la),K]);s=G2.project(shapely.Point(x,y))
            for gg,ss in((G2,s),(G2.reverse(),G2.length-s)):
                if ss<8:continue
                w=gg.interpolate(ss-8);t=df(math.degrees(math.atan2(x-w.x,y-w.y)),hh)+(0 if pn[k]==name else 20)
                if t<75 and(not best or t<best[0]):best=(t,k,gg,ss)
        if not best:break
        _,k,gg,ss=best;seen.add(k);pts=[(u,v) for u,v in gg.coords if gg.project(shapely.Point(u,v))<ss-.5]+pts;L+=ss
    ln=shapely.LineString(pts+E) if len(pts)>1 else None
    return ln and [[round(la+y/K,6),round(lo+x/kx(la),6)] for x,y in ln.simplify(1).coords]
def job(i):
    c=allc[i];q,h,up,nr=pick(i,c);f='u' if up else 'd' if nr else ''
    P=[]
    if q and c[8]!='t' and c[4]!='區間測速':
        a=tan(q[2])
        for hh in ([h] if h is not None else [a,(a+180)%360]):
            w=walk(q,c[0],c[1],hh)
            if w:P.append(w)
    return i,h,f,P
if __name__=='__main__':
    with Pool(4) as p:R=p.map(job,range(len(allc)),chunksize=20)
    ch=[(allc[i],h) for i,h,_,_ in R if h!=allc[i][3]]
    json.dump([[*c[:2],c[6],h] for c,h in ch],open('headings.json','w'),ensure_ascii=False,separators=(',',':'))
    json.dump({'f':[f for _,_,f,_ in R],'h':[h for _,h,_,_ in R],'p':[P for *_,P in R]},open('paths.json','w'))
    print(C.Counter(f for _,_,f,_ in R),'方向改變',len(ch),'改成雙向',sum(h is None for _,h in ch),'路徑',sum(len(P) for *_,P in R))
    # 高架路線取樣點：只保留附近有平面測速點的路段
    D=np.array([allc[i][:2] for i,_,f,_ in R if f=='d']);pts=[];js=np.nonzero(hw)[0]
    seen=set()
    for j in js:
        g=shapely.from_wkb(geo[int(j)].as_py());la0=g.bounds[1];g=shapely.transform(g,lambda a:a*[kx(la0),K])
        for s in np.arange(0,g.length,50):
            p,a,b=g.interpolate(s),g.interpolate(max(0,s-15)),g.interpolate(min(g.length,s+15));la,lo=p.y/K,p.x/kx(la0)
            if np.min(np.hypot((D[:,0]-la)*K,(D[:,1]-lo)*kx(la)))>3000:continue
            h=math.degrees(math.atan2(b.x-a.x,b.y-a.y))%180;k=(round(la*4000),round(lo*4000),round(h/30))
            if k in seen:continue
            seen.add(k);pts.append((la,lo,h))
    # 60 公尺內有任何大致平行的其他道路，就不能單憑位置判斷
    F=[int(not any(not hw[j] and min(df(tan(g),t[2]),df(tan(g)+180,t[2]))<50 for _,j,g in cand(t[0],t[1],60))) for t in pts]
    out=[[round(a,5),round(b,5),round(h),f] for (a,b,h),f in zip(pts,F)]
    json.dump(out,open('decks.json','w'),separators=(',',':'));print('高架取樣',len(out),'旁邊沒有平面道路',sum(F),os.path.getsize('decks.json'))

