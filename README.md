# 測速行車畫面

放在手機支架上看的行車畫面：GPS 時速、前方測速照相距離與速限、區間平均車速。

- 測速點來自政府資料開放平臺（政府資料開放授權條款第 1 版），來源清單見 `sources.json`。
- 定位只在手機上計算，不會傳出去；自己記錄的地點只存在該手機的瀏覽器。
- 資料可能不完整或過期，僅供參考，請以現場標誌為準。

更新資料：把 `sources.json` 列出的檔案存成 `raw/<編號>.csv`，再執行 `python3 build_data.py`。

臺中市的移動式測速清單沒有座標，`extra.json` 是用道路與門牌資料推算的位置（`tools/`），可能有誤差。道路與門牌來自 Overture Maps Foundation，含 © OpenStreetMap contributors（ODbL）。

部分官方座標與地址不符（例如把度分秒直接寫成小數），`fixes.json` 列出已改正的位置。

數字字型 Orbitron 採用 SIL Open Font License 1.1。

臺南市（資料集 139129、53645）與花蓮縣（177297）的科技執法只公布路口名稱，座標由 `tools/geocode_places.py` 依 `tools/places.txt` 換算，結果在 `geocoded.json`。

高雄市移動式測速（169075）只公布路段名稱，`tools/mobile_roads.py` 將路段轉成 `roads.json`，畫面只以文字提示，不計算距離。

區間測速若官方只給一端座標，另一端由 `tools/section_ends.py` 沿道路依公告里程推算，並以沿線其他照相機的里程核對，結果在 `sections_extra.json`（苗栗 178412、南投 171261、基隆 178159 與全國資料）。整段在隧道內的區間（觀音、谷風、東澳、草埔、中仁、仁水、自強、辛亥、鳳鼻）收不到 GPS，只在入口提醒，不計算平均。

`signs.json` 是公路局省道「前有測速取締」警告牌（169929）扣掉前方已有固定桿的地點，由 `tools/warning_signs.py` 產生，代表可能有移動式測速，不是固定位置。
