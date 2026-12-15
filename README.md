# UTA Archive — 完整整合版

這是以你提供的原始 `uta-archive-handoff.zip` 為基礎整合的 GitHub Pages + Python + GitHub Actions 專案。

## 保留的既有網站

- `site/index.html`、`site/assets/` 與原本前台程式保持原樣。
- 原始 `site/data/` 歌曲 CSV、`vtubers.csv`、`index.json`、`covers.csv` 全部保留。
- 整合前對原始網站資料執行唯讀驗證：13 個檔案、42,203 列、0 errors、0 warnings。
- 新歌曲只追加到 `site/data/songs/<vtuber-id>.csv`，保留原始欄位順序與 CRLF；GitHub Pages 會直接讀到新資料。

## 目錄分工

```text
site/                       # GitHub Pages 網站與正式公開 CSV
  index.html
  assets/
  admin/                    # 管理後台
  data/                     # 原始網站資料；新歌追加在這裡
data/                       # 私有流程資料（Repository 公開，但不含金鑰）
  config/channels.json      # 管理頁設定的頻道／播放清單
  aliases/aliases.json      # 人工確認的 Alias，初始空白
  pending/                  # 原始時間軸、待審核、審核紀錄
  cache/                    # 掃描與標準化快取
backend/                    # Python 後端
.github/workflows/          # 定時掃描、設定、審核、Alias 管理
```

## 首次設定

1. 將 ZIP 內容放入單一公開 GitHub Repository。
2. GitHub Pages 的發布來源設為 `main` 分支 `/site`。
3. Repository → Settings → Secrets and variables → Actions：
   - Secret `YOUTUBE_API`：YouTube Data API Key，可用逗號分隔多組。
   - Variable `UTA_ALLOWED_ACTORS`：允許手動觸發管理 Workflow 的 GitHub 帳號，以逗號分隔。
4. Fine-grained PAT 僅需該 Repository 的 **Actions: Read and write**；不要授予 Contents。PAT 只在 `/admin/` 當前頁面的記憶體中使用，不寫入儲存空間。
5. 開啟 `https://<owner>.github.io/<repo>/admin/`（若使用自訂網域則為 `/admin/`），輸入 Owner、Repository、分支與 PAT 解鎖。
6. 在「掃描來源管理」新增 YouTube `/channel/UC...` 頻道或 `list=PL...` 播放清單。
7. 在管理頁手動觸發一次抓歌流程，或等待每 6 小時排程。

## 執行命令

```bash
python -m pip install -r requirements.txt
export YOUTUBE_API='KEY1,KEY2'
python -m backend.main scan
python -m backend.main standardize --mode incremental
python -m backend.main publish
python -m backend.main validate
python -m unittest discover -s tests -v
```

Windows PowerShell 設定 Key：`$env:YOUTUBE_API='KEY1,KEY2'`。

## 資料處理規則

- 掃描設定、原始時間軸、pending、Alias、Cache 與 `processed_run_ids.json` 位於根目錄 `data/`。
- Incremental 以影片 ID、時間戳、原始文字產生穩定 run ID；只有發布流程成功後才寫入已處理清單。Alias 變更會清除 Cache 與 processed run IDs，讓舊 pending/raw 資料可依新規則重新標準化。
- pending JSONL 會依序列化內容去重，避免重試時重複塞入相同待審核項目。
- Canonical 不建立第二份歌曲資料；每次標準化從 `site/data/songs/*.csv` 建立。
- 標準化順序：Cache → 人工 Alias → Canonical exact → difflib similarity（沿用 90% 門檻）。
- AI 清理第一版停用，`backend/ai_cleaner.py` 只保留不呼叫外部 API 的插槽。
- 已在任何歌曲 CSV 出現的影片整部跳過；同一新影片內不同歌曲仍可追加。
- 不確定資料進 `data/pending/publish-pending.jsonl`，不直接寫正式 CSV。
- 人工核准可以選擇建立 Alias；Alias 的 Canonical 必須已存在於正式歌曲 CSV。
- 所有寫入 Workflow 共用 `uta-archive-data-writer` concurrency group；Actions 會更新最新分支後才寫入。

## 管理後台

- 掃描頻道／播放清單管理。
- 待審核歌曲：修改歌名、歌手、核准或駁回。
- Alias 管理：新增、搜尋（瀏覽器內表格）、修改、刪除；Canonical 從正式歌曲 CSV 驗證。
- 抓歌、設定、審核與 Alias Workflow 執行紀錄。
- PAT 不寫入 localStorage、Cookie 或檔案；鎖定或重新整理即清除。

## 重要限制與安全提醒

- GitHub Pages 與 Repository 是公開的，因此 `data/` 中的頻道設定、pending 原始留言、Alias、Cache、審核紀錄也可能公開。不要把私人資料或 API Key 放入這些檔案。YouTube API Key 只放 Secret。
- PAT 只需要 Actions Read/Write；Actions 透過 `GITHUB_TOKEN` 寫入檔案。
- 管理後台目前接受 `/channel/UC...` 頻道 URL 與 `list=PL...` 播放清單 URL；`@handle` 自動解析未納入。
- GitHub Actions 的排程可能延遲；第一次歷史掃描需要跨多次排程續跑。
- 本機測試與靜態檢查不等於已在你的 GitHub Repository 完成部署；需依上述步驟設定 Secrets、Variables、Pages 後進行首次線上驗收。

## 驗證結果（本次整合包）

- `python -m unittest discover -s tests -v`：197 tests passed。
- `python -m backend.main validate --root .`：原始網站 13 個檔案、42,203 列、0 errors、0 warnings。
- Python `compileall`、管理頁 JavaScript `node --check`、4 份 GitHub Actions YAML 解析均通過。
- 原始網站中 17 個非管理頁檔案與資料檔逐位元比對，全部未變更。

以上是本機驗證；尚未連接你的 GitHub 帳號、PAT、Actions 或 YouTube API 做遠端部署驗收。
