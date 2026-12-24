# 展覽公告網站｜GitHub Pages

## 這套程式包含
- `exhibition.html`：展覽網站介面、國家／年份／類別／關鍵字篩選、年度月份統計。
- `exhibitions.json`：網站讀取的展覽資料；首次執行更新程式時會自動建立。
- `sources.json`：自動蒐集來源清單。
- `update_exhibitions.py`：讀取 RSS/Atom 與官方頁面中的 Schema.org Event 資料、分類、翻譯、去重。
- `.github/workflows/update.yml`：GitHub Actions 每日自動執行（台灣時間約 06:20）。

## 放進既有儲存庫
請使用原本的 `Zqj07010413` 儲存庫，**不要覆蓋 `index.html`**。
把本資料夾中的檔案放到儲存庫根目錄，並保留 `.github/workflows/update.yml` 的資料夾層級。**若儲存庫已經有 `exhibitions.json`，請保留原檔，不要用空白檔覆蓋**；更新程式會讀取舊資料並合併新資料。

## 開啟網站
GitHub Pages 網址：
`https://zqj07010413.github.io/Zqj07010413/exhibition.html`

若 Pages 尚未啟用：GitHub 儲存庫 → Settings → Pages → Build and deployment → Deploy from a branch → Branch 選 `main`、資料夾選 `/ (root)` → Save。

## 開啟每日自動更新
GitHub 儲存庫 → Actions → 若首次使用，按啟用 workflows。之後可在 Actions → Update exhibition data → Run workflow 手動測試。
排程為 UTC 22:20，即台灣時間每日 06:20。GitHub 排程可能延遲，並非保證精準在該分鐘執行。

## 新增蒐集來源
編輯 `sources.json`：
- `event_pages`：加入主辦單位的展覽頁面網址與國家。程式會尋找頁面內的 JSON-LD `Event` 結構化資料。
- `rss`：加入公開 RSS/Atom 網址。RSS 項目若沒有明確展期，程式不會把新聞發布日誤當成展覽日期。

## 重要限制（請先看）
「自動蒐集」不是能讀取全網所有網站。每個展覽主辦單位的網站格式不同，有些會封鎖機器人、沒有 RSS，也沒有 Event 結構化資料；這些來源需要另外寫專用解析器或補上官方資料來源。
目前提供的是可運作的蒐集框架與來源清單起點。第一次執行後請到 Actions 查看 log，確認各來源實際抓到幾筆。若某來源顯示 0 筆，不代表該網站沒有展覽，而是該頁面可能沒有可讀的 Event 結構化資料。
Google 翻譯服務為非官方免費介接，可能遇到流量限制；翻譯失敗時會保留原文，避免整個更新流程中斷。
去重以展覽名稱、日期、國家及網址為主；不同年份的同名展覽會保留為不同紀錄。
分類依關鍵字判斷，仍建議人工抽查，避免誤分類。
