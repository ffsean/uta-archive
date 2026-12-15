# UtaArchive（個人用・手動整理）

純靜態網站，無建置、無套件。**資料全在 `data/*.csv`**，推到 GitHub 後用 GitHub Pages 上線。
介面沿用「歌枠一覽 / 曲目 / 翻唱 / 歌手 / 播放清單 + 迷你播放器」的結構，程式全部是自己寫的。

## 資料（你主要編輯的地方）
| 檔案 | 一列代表 |
|---|---|
| `data/songs/<vtuber_id>.csv` | 該歌手的歌枠中的一首歌（**一位歌手一個檔**，已由你的試算表匯入） |
| `data/songs.csv` | 同上格式，放零星手動新增的（可空，只留表頭） |
| `data/index.json` | 由 `validate.py` 自動產生的檔案清單，**不要手改** |
| `data/covers.csv` | 一支翻唱影片（選填，可整支播放） |
| `data/vtubers.csv` | 一位歌手；`songs.csv` 的 `vtuber` 欄填這裡的 `id` |

`songs.csv` 欄位：`date`(YYYY-MM-DD) · `stream_title` · `title` · `artist` · `vtuber` · `video`(11 碼 ID 或網址；網址帶 `&t=` 視為開始時間) · `start`(`1:23:45` / `5:30` / 秒) · `end`(可空：自動取同影片下一首的 start；**每場最後一首請手填**，否則最多只播 5 分鐘) · `note` · `verified`(對過時間軸就填 `y`)。
`covers.csv` 欄位同上，只是沒有 `stream_title`。

用 Excel / 試算表 / VS Code 編輯，存成 **UTF-8 CSV**。

### 從試算表匯入（每位歌手一個分頁）
```bash
python3 scripts/import_xlsx.py 雲端硬碟歌單.xlsx --map "うら飯　紺汰=urameshikonta" --map "來-Ray-=rayray429"
```
- 自動辨識三種排法：備考欄的 `=HYPERLINK(...)`、`timestamp`+`video_id` 兩欄、以及混合。日期統一成 YYYY-MM-DD。
- 轉不出「影片＋開始時間」的列不會進曲庫，會寫到 `import-report/`：
  - `missing_videos.csv`：**缺影片 ID 的直播（每場一行）**。填好 `video` 欄後執行
    `python3 scripts/import_xlsx.py 歌單.xlsx --videos import-report/missing_videos.csv --force`，整場的歌就會補進來。
  - `<id>_unresolved.csv`：逐列的缺漏原因（`no_video` 缺影片、`no_start` 缺時間、`dup_start` 同影片同開始時間）。
- **只選一個資料來源**：匯入後若在 CSV 手動修改，就不要再用 `--force` 重匯（預設已會略過已存在的檔案）。想繼續在試算表維護的話，就不要手改 CSV。

### 快速輸入整場時間軸
把 YouTube 說明欄的歌單貼進來，一次產生整場的列：
```bash
python3 scripts/import_timestamps.py --video https://youtu.be/XXXXXXXXXXX --vtuber bonchan \
  --date 2026-01-01 --title "【歌枠】範例" --end 2:10:00   # 貼上時間軸後 Ctrl-D
```
支援 `1:23:45 曲名 / 原唱`、`01. 5:30 曲名 - 原唱`、`[0:03:10] 曲名／原唱`；加 `--dry-run` 先預覽。產生的列 `verified` 留空，對照影片校對後再填 `y`。

### 檢查資料
```bash
python3 scripts/validate.py            # 格式/重複/未知歌手/時間；有錯誤 exit 1；同時更新 data/index.json
python3 scripts/validate.py --strict   # 連「未校對」「缺 end」也算錯，用來追完整度
```

## 本機預覽與上線
```bash
python3 -m http.server 8000     # http://localhost:8000  （不能用 file:// 開）
```
1. 把這個資料夾的**內容**推到 repo 的 `main`（例如 `ffsean/uta-archive`）
2. Settings → Pages → Source 選 **GitHub Actions**
3. 之後每次 push：先跑 `validate.py`，通過才部署（`.github/workflows/pages.yml`）

## 功能
- **歌枠一覽**：依影片分組，展開看時間軸，可整場播放
- **曲目**：同曲名＋原唱自動合併，顯示「唱過 N 次」，展開比較各版本（同曲名但原唱寫法不同會被當成不同首，請維持一致）
- **歌手**、**翻唱**、搜尋（全形半形、平假名片假名不分；含歌手讀音）、只看已校對、`/` 聚焦搜尋
- **播放**：YouTube 官方內嵌，自動跳到開始時間、到結束時間切下一首；從列表按 ▶ 會把整份列表當佇列；佇列可洗牌、存成播放清單
- **播放清單**：新增/排序/移除、JSON 匯出匯入（只存在瀏覽器，請定期匯出備份）；用「影片+開始秒數」識別，同一首歌不同場的版本不會被當成重複

## 注意
- 被設為禁止嵌入的影片會自動跳下一首；歌曲的 `↗` 可去 YouTube 開啟
- 若之後改了某筆的 `start` 或 `video`，它在播放清單裡的舊紀錄會顯示「資料中已找不到」，可手動移除
- 範例資料（SAMPLE）請在開始前刪除
- `vtubers.csv` 的種子名單（名稱/讀音/頻道 ID）來自你先前提供的備份；若 repo 要公開，建議自行精簡或確認可接受
