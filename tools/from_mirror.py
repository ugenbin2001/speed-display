"""官方網站擋住自動下載的資料，改從 github.com/evan801015/tw-speed-cam 保存的副本轉成 raw/<編號>.csv
用法: python3 from_mirror.py <該專案的 data/cameras.json> ../raw"""
import json,csv,sys,re
T=json.load(open(sys.argv[1],encoding='utf-8'))['cameras']
for i in('172174','169077','177827','178143','173211','67491','146681','38357'):
    R=[t for t in T if any(s.endswith('_'+i) for s in t['sources']) and t['type']!='section_speed']
    with open(f'{sys.argv[2]}/{i}.csv','w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['設置地點','取締項目','速限','拍攝方向','緯度','經度'])
        for t in R:w.writerow([t['address'],'、'.join(x for x in t['items'] if x!='固定測速' or '超速' not in t['items'] and '測速' not in t['items']),t['speedLimit'] or '',t['direction'],t['lat'],t['lng']])
    print(i,len(R))
