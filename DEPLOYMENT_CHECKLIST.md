# 部署與驗收清單

- [ ] 建立單一公開 Repository，將本 ZIP 全部內容推送至 `main`。
- [ ] GitHub Pages 選 `main` / `/site`。
- [ ] 設定 Actions Secret `YOUTUBE_API`。
- [ ] 設定 Actions Variable `UTA_ALLOWED_ACTORS`（GitHub login，不是顯示名稱）。
- [ ] PAT 是 Fine-grained、僅此 Repository、Actions Read and write；不授予 Contents。
- [ ] 確認 Actions workflow permissions 可使用 workflow 設定中的 `contents: write`。
- [ ] 開啟 `/admin/`，解鎖並載入 channels、pending、Alias。
- [ ] 新增一個測試頻道／播放清單，儲存後確認 `data/config/channels.json` 更新。
- [ ] 手動觸發 pipeline，確認掃描 checkpoint 與 raw JSONL 產生。
- [ ] 確認標準化輸出待審核資料或可發布資料。
- [ ] 核准一筆測試歌曲，確認只追加至 `site/data/songs/<id>.csv` 並更新 `site/data/index.json`。
- [ ] 確認 Alias workflow 可新增／修改／刪除，且 canonical 必須存在於歌曲 CSV。
- [ ] 確認前台搜尋可讀取新追加歌曲。
