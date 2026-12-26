# `update_apod_links.py` 使用說明

批次將 APOD Markdown 文章中的 `- 原始文章：` 舊網址（`https://apod.nasa.gov/apod/apYYMMDD.html`）替換為 NASA 新站（`https://science.nasa.gov/image-article/...`）的真實連結。

此腳本**僅修改 `- 原始文章：` 該行連結**，不會更動 Front Matter 中的 `hero:`、`hero_compare:` 或其他內文。

---

## 執行環境與路徑

- 需使用 Python 3（僅使用標準函式庫，無須額外安裝套件）
- 腳本會自動以自身所在位置推算專案根目錄，因此在專案根目錄或 `scripts/` 底下執行皆可
- 預設讀取路徑：`content/daily/<年份>/<月份>/<YYYYMMDD>.md`

---

## 使用方式

### 1. 預覽模式（預設，不會修改檔案）

建議每次執行都先不加 `--apply`，確認抓取到的新網址是否正確：

```bash
# 預覽單一月份（例如 2026 年 12 月）
python3 scripts/update_apod_links.py 2026 12

# 預覽整年度（例如 2026 年）
python3 scripts/update_apod_links.py 2026