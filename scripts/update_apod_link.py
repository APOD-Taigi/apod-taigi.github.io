import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta

# 固定以腳本位置推算專案根目錄，不管在哪個資料夾執行都有效
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
DAILY_ROOT = os.path.join(REPO_ROOT, "content", "daily")

HEADERS = {"User-Agent": "Mozilla/5.0"}

# 匹配「- 原始文章：[標題](https://apod.nasa.gov/apod/apYYMMDD.html)」
OLD_LINK_PATTERN = re.compile(
    r"(-\s*原始文章：\[.*?\]\()(https://apod\.nasa\.gov/apod/ap\d{6}\.html)(\))"
)

def fetch_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

def find_real_article_link(date_str):
    """date_str 格式例如 '20261225'，回傳 (real_link, status)"""
    dt = datetime.strptime(date_str, "%Y%m%d")
    month_name = dt.strftime("%B").lower()  # e.g., december
    day = dt.day                            # e.g., 25 (不補零)
    year = dt.year
    iso_prefix = dt.strftime("%Y-%m-%d")    # e.g., 2026-12-25

    search_key = f"apod-{year}-{month_name}-{day}"
    after = (dt - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00")
    before = (dt + timedelta(days=1)).strftime("%Y-%m-%dT23:59:59")
    api_url = (
        f"https://science.nasa.gov/wp-json/wp/v2/image-article"
        f"?after={after}&before={before}&per_page=100"
    )

    try:
        items = fetch_json(api_url)
    except Exception as e:
        return None, f"API 錯誤: {e}"

    for item in items:
        slug = item.get("slug", "")
        if "apod" not in slug.lower():
            continue
        if (
            item.get("date", "").startswith(iso_prefix)
            or slug == search_key
            or slug.startswith(f"{search_key}-")
        ):
            real_link = item.get("link")
            if real_link:
                return real_link, "OK"
            return None, "找到文章但無 link 欄位"
    return None, "API 查無精準日期"

def parse_args():
    parser = argparse.ArgumentParser(description="批次更新 APOD 原始文章連結為 science.nasa.gov 真連結")
    parser.add_argument("year", help="年份，例如 2026")
    parser.add_argument("month", nargs="?", help="選填：月份，例如 12（不填則跑該年全部月份）")
    parser.add_argument("--apply", action="store_true", help="加上此參數才會真正修改檔案（預設為預覽模式）")
    return parser.parse_args()

def main():
    args = parse_args()
    dry_run = not args.apply

    if args.month:
        target_dir = os.path.join(DAILY_ROOT, args.year, args.month.zfill(2))
        files = sorted(glob.glob(os.path.join(target_dir, "*.md")))
    else:
        target_dir = os.path.join(DAILY_ROOT, args.year)
        files = sorted(glob.glob(os.path.join(target_dir, "*", "*.md")))

    if not files:
        print(f"找不到任何 .md 檔案: {target_dir}")
        sys.exit(1)

    updated = 0
    failed = []

    for path in files:
        fname = os.path.basename(path)
        m_date = re.match(r"^(\d{8})\.md$", fname)
        if not m_date:
            continue
        date_str = m_date.group(1)

        with open(path, "r", encoding="utf-8") as f:
            content = f.read()

        # 只處理「原始文章」還是指向舊 apod.nasa.gov/apod/apYYMMDD.html 的檔案
        m_link = OLD_LINK_PATTERN.search(content)
        if not m_link:
            continue

        old_link = m_link.group(2)
        real_link, status = find_real_article_link(date_str)

        print(f"[{date_str}] {status}")
        print(f"  舊 link: {old_link}")
        if real_link:
            print(f"  新 link: {real_link}")
            if not dry_run:
                new_content = OLD_LINK_PATTERN.sub(
                    rf"\g<1>{real_link}\g<3>",
                    content,
                    count=1,
                )
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new_content)
                updated += 1
        else:
            print("  新 link: (保留原狀)")
            failed.append((date_str, status))

        # 稍微停頓 0.3 秒，避免連續請求被 NASA 伺服器限流
        time.sleep(0.3)

    print("-" * 40)
    if dry_run:
        print("目前為預覽模式（未加上 --apply），尚未修改任何檔案。")
    else:
        print(f"已更新 {updated} 個檔案。")

    if failed:
        print(f"\n共有 {len(failed)} 篇未更新（保留原狀），請稍後手動檢查：")
        for d, s in failed:
            print(f"  - {d}: {s}")

if __name__ == "__main__":
    main()