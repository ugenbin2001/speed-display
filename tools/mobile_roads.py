"""移動式測速只公布路段名稱的縣市：把路段換成沿路取樣點，供畫面提示「這條路常有移動式測速」
用法: python3 mobile_roads.py segment.parquet address.parquet ../raw/169075.csv 高雄市 ../roads.json"""
import sys,csv,json,re,io
SEG,ADR,SRC,CITY,OUT=sys.argv[1:6]
sys.argv=['x',SEG,ADR,'',OUT]
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'geocode_places.py'),encoding='utf-8').read().split('if len(sys.argv)>5')[0])
for x in S:  # 市道、區道編號
    for r in x['routes'] or ():
        if r['ref'] and r['network'] and 'provincial' not in r['network'] and 'freeway' not in r['network']:
            by['#'+norm(r['ref'])].append(shapely.transform(shapely.from_wkb(x['geometry']),lambda a:a*[kx,K]))
names=[];pts=[]
for r in csv.reader(open(SRC,encoding='utf-8-sig')):
    if len(r)<4 or not r[0].strip().isdigit() or not r[1].strip():continue
    raw=r[1].strip().replace('缐','線');d=norm(r[3]);n=re.sub('^'+d,'',norm(raw));q=None
    m=re.match(r'臺(\d+[甲乙丙丁]?)線(.*)',n);c=re.match(r'市道(\d+[甲乙丙丁]?)線?|(高\d+)線(.*)',n)
    t=[]
    if m:t=['@'+m[1]];rest=m[2]
    elif c:t=['#'+(c[1] or c[2]),'#高'+(c[1] or c[2])];rest=c[3] or ''
    else:t=[n];rest=''
    g=[];[g.extend(roads(k,(norm(CITY),d))) for k in t if not g]
    if rest and '至' not in rest:
        z=roads(re.sub('段$','',rest) if not re.search('[一二三四]段$',rest) else rest,(norm(CITY),d))
        if z:g=z
    if not g and n=='復興路二段' and d=='美濃區':g=roads('復興街二段',(norm(CITY),d))
    # 旗甲三路、台17線等官方簡寫
    if not g and (e:=re.fullmatch('(.+)([一二三四])路',n)):g=roads(e[1]+'路'+e[2]+'段',(norm(CITY),d))
    if not g:print('✗ 找不到',raw);continue
    i=len(names);names.append(raw);seen=set();n0=len(pts)
    for l in g:
        for s in range(0,max(1,int(l.length)),70):
            p=l.interpolate(s+min(35,l.length/2));h=bearing(l,p)%180;k=(round(p.x/45),round(p.y/45),round(h/45))
            if k in seen:continue
            seen.add(k);pts.append([round(p.y/K,4),round(p.x/kx,4),round(h),i])
    print(raw,round(sum(l.length for l in g)/1000,1),'公里',len(pts)-n0)
json.dump({'city':CITY,'names':names,'points':pts},open(OUT,'w'),ensure_ascii=False,separators=(',',':'));print(len(names),'條路',len(pts),'點')
