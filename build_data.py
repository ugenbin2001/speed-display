"""把 raw/<資料集編號>.csv 合併成 cameras.json 與 sections.json。來源清單見 sources.json。
用法: python3 build_data.py        缺少的檔案會略過並列出"""
import csv, io, json, math, os, re, sys
DEG = {'北':0,'東北':45,'北東':45,'東':90,'東南':135,'南東':135,'南':180,'西南':225,'南西':225,'西':270,'西北':315,'北西':315}
D = '[東西南北]{1,2}'

def heading(t):
    """行車方向（度）；雙向或看不出來時回傳 None，代表兩個方向都警示"""
    t = re.sub(r'\s', '', t)
    if re.search('雙|多|相向', t): return None
    m = re.findall(f'({D})[向往]({D})', t)
    if m: return DEG.get(m[0][1]) if len(m) == 1 else None
    if len(re.findall('[東西南北]+向', t)) > 1: return None
    m = re.match(f'往({D})(?=$|方|向|車|[(（])', t) or re.match(f'({D})向', t)
    if m: return DEG.get(m[1])
    if t.startswith('南下'): return 180
    if t.startswith('北上'): return 0
    return None

def conflict(h, a):
    """地址寫的方向（如「往西」「南下」）和拍攝方向相反"""
    m = re.search('南下|北上|往([東西南北])(?=$|方|[)）])', a)
    if h is None or not m: return False
    w = {'南下':180,'北上':0}.get(m[0], DEG.get(m[1]))
    return abs((h - w + 540) % 360 - 180) >= 135

def read(p):
    b = open(p, 'rb').read()
    for e in ('utf-8-sig', 'cp950', 'utf-16'):
        try: t = b.decode(e); break
        except UnicodeError: pass
    else: t = b.decode('cp950', 'replace')
    rows = [[c.replace('\ufeff', '').strip() for c in r] for r in csv.reader(io.StringIO(t))]
    # 標題列不一定在第一列
    k = next((i for i, r in enumerate(rows[:6]) if any(re.search('緯|lat', c, re.I) for c in r)), None)
    return [dict(zip(rows[k], r)) for r in rows[k + 1:]] if k is not None else []

def col(r, *pats):
    for p in pats:
        for k, v in r.items():
            if re.search(p, k, re.I): return v
    return ''

def point(r):
    a, b = col(r, '^(?!經).*緯度', 'latitude'), col(r, '經度(?!.*緯)', 'longitude')
    n = [float(x) for x in re.findall(r'\d+\.\d+', a + ' ' + b if a != b else a)][:2]
    if len(n) < 2: n = [float(x) for x in re.findall(r'\d+\.\d+', col(r, '經緯|座標'))][:2]
    if len(n) < 2: return None
    la, lo = sorted(n)  # 有些縣市經緯度填反了
    return (round(la, 6), round(lo, 6)) if 21 < la < 27 and 118 < lo < 123 else None

def metres(a, b, c, d):
    return math.hypot((c - a) * 111195, (d - b) * 111195 * math.cos(math.radians((a + c) / 2)))

def sections(rows, city):
    """只收起點、終點、長度三者對得上的路段"""
    for r in rows:
        f = lambda k: [float(x) for x in re.findall(r'\d+\.\d+', r[k])]
        n = [float(x) for x in re.findall(r'(\d+(?:\.\d+)?)公尺', r['length'])]
        name, lim = r['location'].strip(), int(re.match(r'\d+', r['limit'])[0])
        for a, b, c, d, m in zip(f('start latitude'), f('start longitude'), f('end latitude'), f('end longitude'), n):
            s = metres(a, b, c, d)
            if s <= m * 1.03 and s > m * .3: yield [a, b, c, d, lim, round(m), city, name]
            else: print('  區間長度不符，不計算:', name, round(s), m)

if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__)); os.chdir(here)
    out, sec, missing = [], [], []
    for src in json.load(open('sources.json', encoding='utf-8')):
        p = f"raw/{src['id']}.csv"
        if not os.path.exists(p): missing.append(src); continue
        rows, mode, new, merged, bad = read(p), src['mode'], 0, 0, 0
        if mode == 'section':
            got = list(sections(rows, src['city'])); sec += got
            print(src['city'], src['name'], len(got), '個方向可計算平均'); continue
        base = len(out)
        for r in rows:
            q = point(r)
            if not q:
                bad += any(r.values()); continue
            a = col(r, '^設置地點', '^address$', '設置地址|設置位置|取締地點|測照地點|地點').replace('\n', ' ')
            road = col(r, '^設置路段$')
            if road: a = (road + a).strip()
            d, item = col(r, '方向|行向|^direct$'), col(r, '取締項目|^功能$|^ban$|設備型式|測照型式')
            m = re.search(r'\d+', col(r, '速限|限速|^limit$')); lim = min(map(int, re.findall(r'\d+', col(r, '速限|限速|^limit$')))) if m else 0
            city = col(r, '^cityname$', '^縣市$') if src['id'] == '7320' else src['city']
            h = heading(d)
            if conflict(h, a): h = None
            txt = d + a + item + src['name']
            # 只拍闖紅燈的桿子不是測速
            speed = (mode == 'fixed' and not (item and not re.search('測速|超速|速率|雷達', item))) or '超速' in item and lim
            if mode == 'mobile': kind, t = '可能有移動式測速', 'm'
            elif not speed:
                if '區間測速' in item: continue  # 全國資料已有同一處
                kind = re.sub(r'\s+', '', item) or '科技執法'
                # 只抓違停的是 t；其他（闖紅燈、路口科技執法）可能是測速桿，列為 p，比照測速照相提醒
                its = [x for x in re.split('[、,，;；及]', kind) if x]
                t = 't' if all('停車' in x or '臨停' in x for x in its) else 'p'
            else: kind, t = ('區間測速' if re.search('區間', txt) else '測速與科技執法' if mode == 'tech' else '測速與闖紅燈' if '闖紅燈' in d + a + item else '固定測速'), 'f'
            if t == 'f' and not lim: bad += 1; continue
            if src['id'] != '7320':
                # 全國資料每日更新，已有的測速點就不重複加入
                same = [x for x in out if x[8] == t and metres(*q, x[0], x[1]) < (150 if t == 'f' else 25)
                        and (h is None or x[3] is None or abs((h - x[3] + 540) % 360 - 180) <= 75)]
                if same:
                    merged += 1
                    if mode == 'tech' and t == 'f' and same[0][4] != '區間測速': same[0][4] = '測速與科技執法'
                    continue
            out.append([*q, lim, h, kind, city, a, d, t]); new += 1
        print(src['city'], src['name'][:24], f'新增 {new}，重複 {merged}，無法使用 {bad}')
        if src['id'] == '7320' and new < 1000: sys.exit('全國資料筆數異常，停止更新')
    # 來源給了兩端座標、且各為一個行車方向起點的路段
    for a, b, m in (('金門大橋5K至0.5K', '金門大橋0.4K至5.1K', 4500), ('臺11線129.61至126.13K', '臺11線126.13K至129.61', 3480)):
        x, y = (next((c for c in out if c[6].startswith(k) and c[4] == '區間測速'), None) for k in (a, b))
        if x and y and m * .3 < metres(x[0], x[1], y[0], y[1]) <= m * 1.03:
            for s, e in ((x, y), (y, x)): sec.append([s[0], s[1], e[0], e[1], s[2], 4700 if '0.4K' in s[6] else m, s[5], s[6]])
    # 區間起點若不在全國資料裡就補上提醒
    for s in sec:
        if not any(x[4] == '區間測速' and metres(s[0], s[1], x[0], x[1]) < 150 for x in out):
            out.append([s[0], s[1], s[4], None, '區間測速', s[6], s[7], '', 'f'])
    # 沒有座標、改用地址定位的地點（見 tools/geocode_taichung.py）
    if os.path.exists('extra.json'): out += json.load(open('extra.json', encoding='utf-8'))
    # 官方座標與地址不符的測速點（見 tools/check_positions.py）；官方改正座標後就不再套用
    if os.path.exists('fixes.json'):
        done = 0
        for f in json.load(open('fixes.json', encoding='utf-8')):
            for x in [x for x in out if x[6] == f['address'] and metres(x[0], x[1], *f['old']) < 5]:
                done += 1
                if f['move']: x[:2] = f['new']
                else: out.append([*f['new'], *x[2:]])
        print('修正座標', done)
    # 用實際道路走向取代「南向北」之類的概略方向，並標出高架(u)與高架旁的平面(d)（見 tools/road_match.py）
    if os.path.exists('headings.json'):
        fit = {(x[2], round(x[0], 4), round(x[1], 4), x[3]): x[4:] for x in json.load(open('headings.json', encoding='utf-8'))}
        for x in out:
            if v := fit.get((x[6], round(x[0], 4), round(x[1], 4), x[3])): x[3] = v[0]; x[9:] = [v[1]] if v[1] else []
    for n, v in (('cameras.json', out), ('sections.json', sec)):
        open(n, 'w', encoding='utf-8').write('[\n' + ',\n'.join(json.dumps(x, ensure_ascii=False) for x in v) + '\n]\n')
    c = {k: sum(x[8] == k for x in out) for k in 'fptm'}
    print('測速', c['f'], '闖紅燈與科技執法', c['p'], '違停', c['t'], '移動式', c['m'], '可計算區間', len(sec))
    print('缺少檔案:', '、'.join(f"{x['city']}{x['id']}" for x in missing))
