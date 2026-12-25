# APOD 腳本使用說明 (`update_apod_hero.py`)

本文件說明 `update_apod_hero.py` 的用法。

---

## 1. `update_apod_hero.py`

用於更新 `../content/daily/` 底下文章的圖片欄位（如 `hero` 與 `hero_compare`）。預設為 **預覽模式（dry-run）**，必須加上 `--apply` 才會實際寫入檔案。

### 基本用法

* **預覽模式（預設，不修改任何檔案）**
  ```bash
  # 預覽單一月份（範例：2025 年 8 月）
  python3 update_apod_hero.py 2025 08

  # 預覽整年
  python3 update_apod_hero.py 2025
  ```

* **實際寫入模式（加上 `--apply`）**
  ```bash
  # 實際更新單一月份
  python3 update_apod_hero.py 2025 08 --apply

  # 實際更新整年
  python3 update_apod_hero.py 2025 --apply
  ```

### 操作建議與風險控管
* **先預覽再寫入**：執行 `--apply` 前，建議先不加旗標跑一次，確認輸出結果符合預期，避免誤改到雙圖或非圖片（如影片）條目。
* **版控檢查**：執行 `--apply` 後，可使用 `git diff` 檢查實際變更；若發現非預期修改，可透過 `git checkout` 或 `git reflog` 還原。

---

## 2. `2025.py`

用於處理 2025 年度 APOD 資料的批次腳本。

### 基本用法（待確認）
```bash
python3 2025.py
```

* 若腳本支援 `--apply` 或其他指定月份／日期的參數，請依實際程式碼補充。
* 可先執行以下指令確認支援的所有參數：
  ```bash
  python3 update_apod_hero.py --help
  python3 2025.py --help
  ```