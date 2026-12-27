# `finalize_apod.py` 使用說明

`finalize_apod.py` 是 `apod.tw` 每日文章定稿用的輔助腳本。當你潤飾完成 `## [漢羅]` 與 `## [POJ]` 區塊後，執行此腳本即可一鍵完成最後的格式同步與 `KIP`（台羅）轉寫。

## 主要功能

1. **修正 `mailto:` 連結**
   * 自動檢查並還原殘留的 ` at `、` dot ` 空白混淆寫法為標準 Email 格式（`mailto:user@example.com`）。
2. **同步 Frontmatter 標題**
   * 自動讀取 `## [漢羅]` 的標題，同步更新至文章開頭的 `title:` 欄位。
3. **POJ 自動轉 KIP（白話字 → 台羅）**
   * 讀取 `## [POJ]` 標題與內文，自動產生並覆蓋 `## [KIP]` 區塊。
   * 內建完整轉換規則與雙母音調符移位（支援二、三、五、七、八、六、九聲組合用調符）：
     * 聲母：`ch` → `ts`、`chh` → `tsh`
     * 韻母：`o͘` → `oo`（調符保留在第一個 `o`）、`oa`/`oe` → `ua`/`ue`、`ek`/`eng` → `ik`/`ing`
     * 調符移位：`óe` → `ué`、`óa` → `uá`、`úi` → `uí`、`íu` → `iú` 等
     * 鼻化音：`ⁿ` → `nn`

## 使用方式

在專案的 `scripts/` 目錄下執行：

### 1. 直接輸入日期（推薦）
支援 **8 碼（YYYYMMDD）** 或 **6 碼（YYMMDD）**，腳本會自動對應到 `../content/daily/YYYY/MM/YYYYMMDD.md`：

```bash
python finalize_apod.py 20261226
# 或
python finalize_apod.py 261226