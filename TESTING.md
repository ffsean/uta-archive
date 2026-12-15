# 測試與驗收

## 自動測試

在 Repository 根目錄執行：

```bash
python -m unittest discover -s tests -v
```

本次整合包結果：**197 tests passed**。

## 靜態檢查

```bash
python -m compileall -q backend tests
node --check site/admin/assets/admin.js
python -m backend.main validate --root .
```

4 份 `.github/workflows/*.yml` 已使用 YAML parser 驗證可解析。

## 原始網站資料驗證

```text
ok: true
files_checked: 13
rows_checked: 42203
errors: 0
warnings: 0
```

整合時以 SHA-256 比對原始 ZIP 的網站檔案；原有 17 個非管理後台檔案（包含原始前台程式及資料 CSV）均保持位元一致。

## 尚待線上驗收

本機測試不會驗證真實 GitHub 權限、GitHub Pages 發布、YouTube API 配額與遠端 Actions 執行。這些需在使用者自己的 Repository 設定 Secrets、Variables、Pages 後執行首次線上測試。
