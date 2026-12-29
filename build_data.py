"""把 raw/<資料集編號>.csv 合併成 cameras.json 與 sections.json。來源清單見 sources.json。
用法: python3 build_data.py        缺少的檔案會略過並列出"""
import csv, io, json, math, os, re, sys
DEG = {'北':0,'東北':45,'北東':45,'東':90,'東南':135,'南東':135,'南':180,'西南':225,'南西':225,'西':270,'西北':315,'北西':315}
D = '[東西南北]{1,2}'

def heading(t):
    """行車方向（度）；雙向或看不出來時回傳 None，代表兩個方向都警示"""
    t = re.sub(r'\s', '', t)
    if re.search('雙|多|相向|東西|南北', t): return None
    m = re.findall(f'({D})[向往]({D})', t)
    if m:
        if len(m) > 1: return None
        a, b = DEG.get(m[0][0]), DEG.get(m[0][1])
        # 「西往北」是由西邊開來再左轉，警示要看開來的方向
        return (a + 180) % 360 if None not in (a, b) and abs((a - b + 540) % 360 - 180) == 90 else b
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
    if k is None: return []
    head = [re.sub(r'(?<=[^\x00-\x7f])\s+(?=[^\x00-\x7f])', '', c) for c in rows[k]]
    return [dict(zip(head, r)) for r in rows[k + 1:]]

def col(r, *pats):
    for p in pats:
        for k, v in r.items():
            if re.search(p, k, re.I): return v
    return ''

def point(r):
    a, b = col(r, '^(?!經).*緯度', 'latitude', '^座標緯'), col(r, '經度(?!.*緯)', 'longitude', '^座標經')
    if re.fullmatch(r'2[1-6]\d{6}', a): a = a[:2] + '.' + a[2:]  # 漏打小數點
    n = [float(x) for x in re.findall(r'\d+\.\d+', a + ' ' + b if a != b else a)][:2]
    if len(n) < 2: n = [float(x) for x in re.findall(r'\d+\.\d+', col(r, '經緯|座標'))][:2]
    if len(n) < 2: return None
    la, lo = sorted(n)  # 有些縣市經緯度填反了
    return (round(la, 6), round(lo, 6)) if 21 < la < 27 and 118 < lo < 123 else None

def core(a):
    """去掉行政區與括號說明，只留道路與里程"""
    a = re.sub(r'[(（].*?[)）]|\s', '', a).replace('台', '臺')
    return re.sub('^.{1,3}[縣市](?!道)|^.{1,3}[鄉鎮市區](?!道)', '', re.sub('^.{2}[縣市](?!道)', '', a))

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
    org, more, keep = {}, {}, []  # 每筆的來源、合併進來的取締項目（以物件辨識，keep 避免編號被重複使用）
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
            a = col(r, '^設置地點', '^address$', '^location$', '設置地址|設置位置|取締地點|測照地點|地點').replace('\n', ' ')
            road = col(r, '^設置路段$')
            if road: a = (road + a).strip()
            d, item = col(r, '方向|行向|^direct$'), col(r, '取締項目|取締$|^item$|^功能$|^ban$|設備型式|測照型式')
            m = re.search(r'\d+', col(r, '速限|限速|^limit$')); v = col(r, '速限|限速|^limit$')
            if x := re.search(r'小車 ?(\d+)|(\d+) ?\(其他車種\)', v): v = x[1] or x[2]  # 大小車速限不同時用小車的
            m = m and re.search(r'\d+', v); lim = (max if re.fullmatch(r'\d+ ?/ ?\d+', v) else min)(map(int, re.findall(r'\d+', v))) if m else 0  # 60/40 是快車道/慢車道
            city = col(r, '^cityname$', '^縣市$') if src['id'] == '7320' else src['city']
            if item == a: item = col(r, '種類')
            if x := re.fullmatch(r'科技執法偵測\((.+)\)', item): item = re.sub('違停', '違規停車', re.sub('、?或?其他未依', '、未依', x[1])).strip('、')
            h = heading(d or (re.search('[東西南北]向$', a) or [''])[0])
            if conflict(h, a): h = None
            txt = d + a + item + src['name']
            # 只拍闖紅燈的桿子不是測速
            speed = (mode == 'fixed' and not (item and not re.search('測速|超速|速率|雷達', item))) or re.search('超速|測速', item) and '區間' not in item and lim
            if mode == 'mobile': kind, t = '可能有移動式測速', 'm'
            elif not speed:
                if '區間' in item + d or '區間平均' in col(r, '種類'): continue  # 全國資料已有同一處
                kind = re.sub(r'\s+', '', item) or '科技執法'
                if '各項違規' in kind: kind = '闖紅燈、違規左轉' if '左轉' in kind and '二段' not in kind else '闖紅燈、違規右轉' if '右轉' in kind else '路口違規'
                if kind == '違左': kind = '違規左轉'
                # 只抓違停的是 t；其他（闖紅燈、路口科技執法）可能是測速桿，列為 p，比照測速照相提醒
                its = [x for x in re.split('[、,，;；及]', kind) if x]
                t = 't' if all(re.search('停車|臨停|大型車|大貨車|上、?下客|上$|下客|攬客|限制車種|禁行車種|禁行車|機車行駛行|行人?道', x) for x in its) else 'p'
            else: kind, t = ('區間測速' if re.search('區間', txt) else '測速與科技執法' if mode == 'tech' else '測速與闖紅燈' if '闖紅燈' in d + a + item else '固定測速'), 'f'
            if src['id'] == '25935' and '區間' in col(r, '^型式$'): continue  # 桃園區間另外處理
            if src.get('skip_t') and (t == 't' or re.fullmatch('車輛行駛(.時段性.)?禁行路段', kind)): continue  # 違停、大貨車、人行道不收
            if t == 'f' and not lim: bad += 1; continue
            if src['id'] != '7320':
                # 全國資料每日更新，已有的測速點就不重複加入
                same = [x for x in out if x[8] == t and metres(*q, x[0], x[1]) < (150 if t == 'f' else 70 if src.get('skip_t') else 25)
                        and (h is None or x[3] is None or abs((h - x[3] + 540) % 360 - 180) <= 75)]
                if not same and t == 'f' and src.get('skip_t'):  # 同一支桿子、兩份官方資料座標不同
                    same = [x for x in out if x[8] == 'f' and core(x[6]) == core(a) and metres(*q, x[0], x[1]) < 2500]
                if same:
                    merged += 1
                    if item and mode != 'mobile': more.setdefault(id(same[0]), []).append(item)
                    if mode == 'tech' and t == 'f' and same[0][4] != '區間測速': same[0][4] = '測速與科技執法'
                    continue
            out.append([*q, lim, h, kind, city, a, d, t]); new += 1
            org[id(out[-1])] = (src['id'], src.get('updated')); keep.append(out[-1])
            if t == 'f' and item: more[id(out[-1])] = [item]
        print(src['city'], src['name'][:24], f'新增 {new}，重複 {merged}，無法使用 {bad}')
        if src['id'] == '7320' and new < 1000: sys.exit('全國資料筆數異常，停止更新')
    # 來源給了兩端座標、且各為一個行車方向起點的路段
    for a, b, m in (('金門大橋5K至0.5K', '金門大橋0.4K至5.1K', 4500), ('臺11線129.61至126.13K', '臺11線126.13K至129.61', 3480)):
        x, y = (next((c for c in out if c[6].startswith(k) and c[4] == '區間測速'), None) for k in (a, b))
        if x and y and m * .3 < metres(x[0], x[1], y[0], y[1]) <= m * 1.03:
            for s, e in ((x, y), (y, x)): sec.append([s[0], s[1], e[0], e[1], s[2], 4700 if '0.4K' in s[6] else m, s[5], s[6]])
    # 高雄市兩個方向各給一個座標（來源 169081）；台3線那組給的是終點
    for x in ((22.669723, 120.343016, 22.659094, 120.340722, 50, 1308, '松藝路(往圓山路)'), (22.659094, 120.340722, 22.669723, 120.343016, 50, 1299, '松藝路(往八德南路)'),
              (22.924803, 120.421616, 22.920963, 120.43893, 50, 2885, '市道182線28.9K至31.8K(往內門)'), (22.920963, 120.43893, 22.924803, 120.421616, 50, 2877, '市道182線31.8K至28.9K(往龍崎)'),
              (23.000528, 120.468194, 22.975608, 120.468689, 60, 2831, '台3線389.5K至392.5K(往南)'), (22.975608, 120.468689, 23.000528, 120.468194, 60, 2859, '台3線392.5K至389.5K(往北)')):
        sec.append([*x[:6], '高雄市', x[6]])
    # 臺中市的起終點座標分散在兩份檔案，直接列出（來源 170673、172725、7320）
    for x in ((24.218794, 120.52299, 24.270888, 120.545327, 90, 6169, '台61線157.8K至151.6K(南向北)'),
              (24.301273, 120.554559, 24.230561, 120.528014, 90, 8312, '台61線148.1K至156.4K(北向南)'),
              (24.18763, 120.57346, 24.202772, 120.568183, 50, 1767, '向上路六段(中興路口至自立路口)')):
        sec.append([*x[:6], '臺中市', x[6]])
    # 臺南市龍崎：全國資料的座標離實際里程約 6 公里，改用同路段照相機（27.68K、28.23K、28.5K）的里程換算
    out = [x for x in out if not (x[4] == '區間測速' and x[6].startswith('市道182線27.2248') and metres(x[0], x[1], 22.950447, 120.38326) < 5)]
    for x in ((22.939736, 120.422823, 22.930968, 120.420968, 50, 1133, '市道182線27.2K至28.4K(往高雄)'),
              (22.930968, 120.420968, 22.939898, 120.422921, 50, 1147, '市道182線28.3K至27.2K(往關廟)')):
        sec.append([*x[:6], '臺南市', x[6]])
    # 官方只給一端座標的區間：另一端沿道路依公告里程推算（最後一欄是起點的行車方向）
    if os.path.exists('sections_extra.json'): sec += json.load(open('sections_extra.json', encoding='utf-8'))
    # 區間起點若不在全國資料裡就補上提醒
    for s in sec:
        if not any(x[4] == '區間測速' and metres(s[0], s[1], x[0], x[1]) < 150 for x in out):
            out.append([s[0], s[1], s[4], None, '區間測速', s[6], s[7], '', 'f'])
    # 沒有座標、改用地址定位的地點（見 tools/geocode_taichung.py）
    if os.path.exists('extra.json'): out += json.load(open('extra.json', encoding='utf-8'))
    # 官方只寫路口、沒有座標的科技執法（見 tools/geocode_places.py）；同一處已有不分方向的測速點就不重複
    if os.path.exists('geocoded.json'):
        n = 0
        for g in json.load(open('geocoded.json', encoding='utf-8')):
            if any(x[8] in ('fp' if g[8] != 't' else 'fpt') and x[4] != '區間測速' and (x[3] is None or x[3] == g[3]) and metres(x[0], x[1], g[0], g[1]) < (100 if x[8] == 'f' else 40) for x in out): continue
            out.append(g); n += 1
        print('以路口定位', n)
    # 官方座標與地址不符的測速點（見 tools/check_positions.py）；官方改正座標後就不再套用
    if os.path.exists('fixes.json'):
        done = 0
        for f in json.load(open('fixes.json', encoding='utf-8')):
            if f.get('drop'): continue
            for x in [x for x in out if x[6] == f['address'] and metres(x[0], x[1], *f['old']) < 5]:
                done += 1
                if f['move']: x[:2] = f['new']
                elif not any(y[8] == x[8] and y[2] == x[2] and metres(y[0], y[1], *f['new']) < 150 for y in out): out.append([*f['new'], *x[2:]])
        # 兩份官方資料位置不同，且其中一個離地址寫的道路很遠：刪掉錯的
        gone = [f for f in json.load(open('fixes.json', encoding='utf-8')) if f.get('drop')]
        out = [x for x in out if not any(x[6] == f['address'] and metres(x[0], x[1], *f['old']) < 5 for f in gone)]
        print('修正座標', done)
    # 用實際道路走向取代「南向北」之類的概略方向，並標出高架(u)與高架旁的平面(d)（見 tools/road_match.py）
    if os.path.exists('headings.json'):
        fit = {(x[2], round(x[0], 4), round(x[1], 4), x[3]): x[4:] for x in json.load(open('headings.json', encoding='utf-8'))}
        for x in out:
            if v := fit.get((x[6], round(x[0], 4), round(x[1], 4), x[3])): x[3] = v[0]; x[9:] = [v[1]] if v[1] else []
    # 臺東縣台9戊線的區間沒有公布速限，只提醒、不計算平均（來源 179389）
    for a, b, h in ((22.27795, 120.864564, '往南'), (22.25491, 120.841083, '往北')):
        out.append([a, b, 0, None, '區間測速', '臺東縣', f'臺9戊線3.94K至9.92K(森永至壽卡，{h})', '', 'p'])
    # 國道匝道儀控的闖紅燈照相（來源 100856）；r 代表只在匝道的車速下提醒，主線車流不提醒
    if os.path.exists('ramps.json'): out += json.load(open('ramps.json', encoding='utf-8'))
    # 省道「前有測速取締」警告牌，前方沒有固定桿的地點（見 tools/warning_signs.py）
    if os.path.exists('signs.json'): out += json.load(open('signs.json', encoding='utf-8'))
    # 國道警察各隊取締點，由里程換算座標（見 tools/freeway_mobile.py）；同向 200 公尺內已有固定桿的不重複
    if os.path.exists('freeway.json'):
        fix = [x for x in out if x[8] == 'f' and x[6].startswith(('國道', '台2己'))]
        out += [g for g in json.load(open('freeway.json', encoding='utf-8')) if not any(metres(x[0], x[1], g[0], g[1]) < 200 and (x[3] is None or abs((x[3] - g[3] + 540) % 360 - 180) < 75) for x in fix)]
    # 新竹市移動式清單、臺中市以事故資料定位的地點（見 tools/more_mobile.py）；同一處已有的不重複
    if os.path.exists('mobile_extra.json'):
        n = 0
        for g, u, d in json.load(open('mobile_extra.json', encoding='utf-8')):
            if any(x[8] in 'fm' and metres(x[0], x[1], g[0], g[1]) < 80 and (x[3] is None or g[3] is None or abs((x[3] - g[3] + 540) % 360 - 180) < 75) for x in out): continue
            out.append(g); org[id(g)] = (u, d); keep.append(g); n += 1
        print('補充移動式', n)
    out = [x for x in out if x[8] != 't']  # 只抓違停、大貨車、人行道的不提醒
    for n, v in (('cameras.json', out), ('sections.json', sec)):
        open(n, 'w', encoding='utf-8').write('[\n' + ',\n'.join(json.dumps(x, ensure_ascii=False) for x in v) + '\n]\n')
    from points import write; write(out, org, more)
    c = {k: sum(x[8] == k for x in out) for k in 'fptm'}
    print('測速', c['f'], '闖紅燈與科技執法', c['p'], '違停', c['t'], '移動式', c['m'], '可計算區間', len(sec))
    print('缺少檔案:', '、'.join(f"{x['city']}{x['id']}" for x in missing))
