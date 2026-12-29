# 測速行車畫面

放在手機支架上看的行車畫面「微光」：GPS 時速、前方取締點的距離、類型與速限、區間平均車速。沒有聲音。

- 測速點來自政府資料開放平臺（政府資料開放授權條款第 1 版），來源清單見 `sources.json`。
- 定位只在手機上計算，不會傳出去；自己記錄的地點只存在該手機的瀏覽器。
- 資料可能不完整或過期，僅供參考，請以現場標誌為準。

更新資料：把 `sources.json` 列出的檔案存成 `raw/<編號>.csv`，再執行 `python3 build_data.py`。

臺中市的移動式測速清單沒有座標，`extra.json` 是用道路與門牌資料推算的位置（`tools/`），可能有誤差。道路與門牌來自 Overture Maps Foundation，含 © OpenStreetMap contributors（ODbL）。

部分官方座標與地址不符（例如把度分秒直接寫成小數），`fixes.json` 列出已改正的位置。

臺南市（資料集 139129、53645）與花蓮縣（177297）的科技執法只公布路口名稱，座標由 `tools/geocode_places.py` 依 `tools/places.txt` 換算，結果在 `geocoded.json`。

高雄市移動式測速（169075）只公布路段名稱，`tools/mobile_roads.py` 將路段轉成 `roads.json`，畫面只以文字提示，不計算距離。

區間測速若官方只給一端座標，另一端由 `tools/section_ends.py` 沿道路依公告里程推算，並以沿線其他照相機的里程核對，結果在 `sections_extra.json`（苗栗 178412、南投 171261、基隆 178159 與全國資料）。整段在隧道內的區間（觀音、谷風、東澳、草埔、中仁、仁水、自強、辛亥、鳳鼻）收不到 GPS，只在入口提醒，不計算平均。

`signs.json` 是公路局省道「前有測速取締」警告牌（169929）扣掉前方已有固定桿的地點，由 `tools/warning_signs.py` 產生，代表可能有移動式測速，不是固定位置。

`ramps.json` 是國道匝道的闖紅燈照相（100856），只在時速 60 以下提醒，避免主線車流誤報；桃園南下環道、舊正交流道的官方座標有誤，已依交流道位置處理。

`tools/places.txt` 內嘉義市的科技執法路口依 2022–2025 年新聞報導整理，不是官方清單；新北市 6 處只出現在新北市警察局的 PDF（1141224 修訂）。所有縣市只抓違停、大貨車、人行道的地點都不收。

苗栗、南投、新竹縣市、嘉義縣、屏東與高雄部分官方網站擋住自動下載，改用 [evan801015/tw-speed-cam](https://github.com/evan801015/tw-speed-cam) 保存的官方資料副本（`tools/from_mirror.py`）。

`freeway.json` 是國道公路警察局各隊的取締點，原始資料只有路線、方向與里程（`tools/freeway_mobile.txt`，使用者提供的圖表），由 `tools/freeway_mobile.py` 沿國道路線換算座標。以固定測速桿驗證，誤差中位數約 25 公尺、九成在 250 公尺內。

## 畫面用的資料

畫面讀取 `points.json`（由 `build_data.py` 呼叫 `points.py` 產生），每筆一個物件：`id, types, lat, lon, heading, limit, city, place, source, updated`。
公告沒寫速限的地點由 `tools/fill_limits.py` 補上，並以 `limitSource` 註記依據：`osm` 路網速限、`near` 同一條路 1 公里內測速點的公告速限、`accident` 警政署交通事故資料記載的速限、`taipei` 臺北市道路速限表、`freeway` 高速公路局速限表。來源互相矛盾或查不到的一律為 null，列在 `待確認清單.csv`。以已知速限的測速點驗證：整體約 89% 正確，兩個以上來源一致時約 93%，國道約 98%。
`typesUnknown` 表示公告只寫「科技執法」，畫面暫以闖紅燈圖示表示。`path` 是公告整段路的移動式測速，距離算到路段起點。

`mobile_extra.json` 由 `tools/more_mobile.py` 產生：新竹市警察局的移動式清單，以及用事故資料的門牌與路口座標定位的臺中市移動式地點。

更新後的順序：`build_data.py` → `tools/fill_limits.py` → `build_data.py`。
