"""把 build_data.py 的結果寫成畫面用的 points.json（每筆一個物件），並列出待確認清單 pending.json"""
import json, math, os, re
ORDER = ['speed', 'mobile', 'redlight', 'pedestrian', 'turn', 'line', 'clear', 'parking']  # 畫面最多三個圖示，重要的在前
RULES = (('pedestrian', '讓行人|讓人|暫停讓'), ('redlight', '紅燈|路口違規|路口各項違規|路口多功能'), ('clear', '淨空'), ('parking', '停車(?!再開)|臨停|違停'),
         ('turn', '轉彎(?!車占)|左轉(?!車占)|右轉(?!車占)|迴轉|兩段式|違左'), ('line', '標誌|標線|號誌|標字|雙白|雙黃|槽化|跨越|禁行機車|機車道|專用道|專用車道|車道|逆向|路肩'), ('speed', '超速|測速|速率'))
SKIP = '大貨車|大型車|砂石車|人行道|安全帶|禁行路段'

def kinds(text):
    """公告的取締項目 → (類型, 對應不到的項目)"""
    t, no = set(), []
    text = re.sub(r'[(（][^)）]*[)）]?', '', text)
    for x in re.split('[、,，;；。及兼]', text):
        x = x.strip()
        if not x or x in ('科技執法', '路口科技執法監測', '固定式', '桿式'): continue
        if re.search(SKIP, x): no.append(x); continue
        k = next((k for k, p in RULES if re.search(p, x)), None)
        t.add(k) if k else no.append(x)
    return t, no

def near(a, b): return math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0]))) * 111195
def turn(a, b): return abs((a - b + 540) % 360 - 180)
def key(x): return x[6], round(x[0], 4), round(x[1], 4), x[3]

def write(out, org, more):
    lim = {(a, b, c, h): (v, s) for a, b, c, h, v, s in json.load(open('limits.json', encoding='utf-8'))} if os.path.exists('limits.json') else {}
    # 沒有經過 raw/ 的地點，來源寫在檔案說明裡
    side = {}
    for f, s, u in (('signs.json', 'https://data.gov.tw/dataset/169929', None), ('ramps.json', 'https://data.gov.tw/dataset/100856', None),
                    ('freeway.json', '國道公路警察局各隊取締點里程表', None), ('extra.json', '臺中市移動式測速取締地點清單', None), ('geocoded.json', '各縣市科技執法公告（見 tools/places.txt）', None)):
        if os.path.exists(f):
            for x in json.load(open(f, encoding='utf-8')): side[(x[6], round(x[0], 4), round(x[1], 4))] = (s, u)
    P, pend, unmapped = [], [], []
    for x in out:
        o = org.get(id(x)); s, u = ((o if o[0].startswith('http') else ('https://data.gov.tw/dataset/' + re.match(r'\d+', o[0])[0], o[1])) if o else side.get((x[6], round(x[0], 4), round(x[1], 4)), ('見 sources.json', None)))
        t, no, note = set(), [], None
        if x[8] == 'm': t = {'mobile'}
        else:
            for w in [x[4], *more.get(id(x), [])]:
                a, b = kinds(w); t |= a; no += b
            if x[8] == 'f': t.add('speed')
            elif not t and not no: t, note = {'redlight'}, True  # 只寫「科技執法」，沒寫項目
            elif x[4] == '區間測速': t = {'speed'}
        no = list(dict.fromkeys(no))
        if no: unmapped.append({'city': x[5], 'place': x[6], 'items': no, 'kept': bool(t)})
        if not t: continue
        p = {'types': sorted(t, key=ORDER.index), 'lat': x[0], 'lon': x[1], 'heading': x[3], 'limit': x[2] or None, 'city': x[5], 'place': x[6], 'source': s, 'updated': u}
        if not x[2]:
            v, why = lim.get(key(x), (0, '尚未查詢'))
            if v: p['limit'], p['limitSource'] = v, why
            else: p['_why'] = why
        if x[4] == '區間測速': p['section'] = True
        if x[9:]: p['flag'] = x[9]
        if note: p['typesUnknown'] = True
        P.append(p)
    for p in P:  # 臺北市警察局清單的完整取締項目（資料平臺只寫闖紅燈）
        if p['place'] == '重慶南路3段和平西路口': p['types'] = ['redlight', 'pedestrian', 'turn', 'line']
    # 同一路口、同一方向的多筆合併成一筆
    done, merged = [], 0
    for p in sorted(P, key=lambda p: ('speed' not in p['types'], p['limit'] is None)):
        q = None
        if p['types'] != ['mobile'] and not p.get('flag') and not p.get('section'):
            for y in done:
                if abs(y['lat'] - p['lat']) < .0005 and y['types'] != ['mobile'] and not y.get('flag') and not y.get('section') and near((y['lat'], y['lon']), (p['lat'], p['lon'])) < 40 \
                   and (y['heading'] == p['heading'] or None not in (y['heading'], p['heading']) and turn(y['heading'], p['heading']) <= 30): q = y; break
        if not q: done.append(p); continue
        merged += 1
        t = set(q['types']) | (set() if p.get('typesUnknown') else set(p['types']))
        if q.get('typesUnknown') and not p.get('typesUnknown'): t = set(p['types']); q.pop('typesUnknown')
        q['types'] = sorted(t, key=ORDER.index)
        if q['limit'] is None and p['limit']: q['limit'] = p['limit']; q['limitSource'] = p.get('limitSource', '同路口公告'); q.pop('_why', None)
    # 公告整段路的移動式測速：每段路兩端各一筆，path 從該端開始，距離算到起點
    if os.path.exists('roads.json'):
        r = json.load(open('roads.json', encoding='utf-8'))
        for i, n in enumerate(r['names']):
            q = [p for p in r['points'] if p[3] == i]
            if len(q) < 2: continue
            a = max(q, key=lambda p: near(p, q[0])); b = max(q, key=lambda p: near(p, a))
            for s, e in ((a, b), (b, a)):
                g = math.degrees(math.atan2((e[1] - s[1]) * math.cos(math.radians(s[0])), e[0] - s[0])) % 360
                h = s[2] if turn(s[2], g) < 90 else (s[2] + 180) % 360
                v, why = lim.get((r['city'] + n, 0, 0, None), (0, '尚未查詢'))
                p = {'types': ['mobile'], 'lat': s[0], 'lon': s[1], 'heading': h, 'limit': v or None, 'city': r['city'], 'place': n, 'source': 'https://data.gov.tw/dataset/169075', 'updated': None,
                     'path': [q2[:2] for q2 in sorted(q[::4], key=lambda p: near(p, s))] + [e[:2]], 'flag': 's'}
                if v: p['limitSource'] = why
                else: p['_why'] = why
                done.append(p)
    for i, p in enumerate(done, 1): p['id'] = i
    if os.path.exists('unlocated.json'): pend += json.load(open('unlocated.json', encoding='utf-8'))  # 查不到座標，沒有收錄
    for p in done:
        why = p.pop('_why', None)
        if p['limit'] is None: pend.append({'id': p['id'], 'city': p['city'], 'place': p['place'], 'types': p['types'], 'need': '速限', 'why': why})
        if p.get('typesUnknown'): pend.append({'id': p['id'], 'city': p['city'], 'place': p['place'], 'types': p['types'], 'need': '取締項目', 'why': '公告只寫科技執法'})
    dump = lambda f, v: open(f, 'w', encoding='utf-8').write('[\n' + ',\n'.join(json.dumps(x, ensure_ascii=False, separators=(',', ':')) for x in v) + '\n]\n')
    dump('points.json', [{'id': p['id'], **{k: v for k, v in p.items() if k != 'id'}} for p in done]); dump('pending.json', pend); dump('unmapped.json', unmapped)
    print('points.json', len(done), '筆；同路口合併', merged, '；缺速限', sum(p['limit'] is None for p in done), '；項目不明', sum(bool(p.get('typesUnknown')) for p in done), '；有對不到的項目', len(unmapped), '，其中整筆略過', sum(not x['kept'] for x in unmapped))
