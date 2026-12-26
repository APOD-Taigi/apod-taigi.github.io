import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime

# 固定以腳本位置推算專案根目錄，不管在哪個資料夾執行都有效
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
DAILY_ROOT = os.path.join(REPO_ROOT, "content", "daily")

HEADERS = {"User-Agent": "Mozilla/5.0"}

def fetch_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

def extract_images_from_item(item, source_tag=""):
    """從單一 WordPress API item 抽出圖片網址，統一轉為 dynamicimage 路徑"""
    html = item.get("content", {}).get("rendered", "")
    matches = re.findall(
        r'https://assets\.science\.nasa\.gov/(?:content/dam|dynamicimage/assets)/science/cds/apod/[^"\'\s<>\\]+',
        html,
    )
    if not matches:
        return None, f"找到文章但無圖片: {item.get('link')}"

    cleaned = [m.replace("\\/", "/") for m in matches]
    img_matches = [
        m for m in cleaned
        if re.search(r"\.(jpg|jpeg|png|gif|webp)(\?|$)", m, re.IGNORECASE)
    ]
    if not img_matches:
        return None, f"找到文章但無圖片: {item.get('link')}"

    seen = set()
    unique_urls = []
    for m in img_matches:
        base_url = m.split("?")[0]
        dyn_url = base_url.replace(
            "/content/dam/science/cds/apod/",
            "/dynamicimage/assets/science/cds/apod/",
        )
        if dyn_url in seen:
            continue
        seen.add(dyn_url)

        if not base_url.lower().endswith(".gif"):
            unique_urls.append(f"{dyn_url}?w=1080&fit=clip")
        else:
            unique_urls.append(dyn_url)

    suffix = f" ({source_tag})" if source_tag else ""
    if len(unique_urls) >= 2:
        return unique_urls[:2], f"OK (雙圖{suffix})"
    return unique_urls[:1], f"OK{suffix}"

def find_new_image_url(date_str):
    """date_str 格式例如 '20250901'"""
    dt = datetime.strptime(date_str, "%Y%m%d")
    month_name = dt.strftime("%B").lower()  # e.g., september
    day = dt.day                            # e.g., 1 (不補零)
    year = dt.year
    iso_prefix = dt.strftime("%Y-%m-%d")    # e.g., 2025-09-01

    search_key = f"apod-{year}-{month_name}-{day}"
    from datetime import timedelta
    after = (dt - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00")
    before = (dt + timedelta(days=1)).strftime("%Y-%m-%dT23:59:59")
    api_url = (
        f"https://science.nasa.gov/wp-json/wp/v2/image-article"
        f"?after={after}&before={before}&per_page=100"
    )

    def match_item(items, source_tag=""):
        for item in items:
            slug = item.get("slug", "")
            if "apod" not in slug.lower():
                continue
            if (
                item.get("date", "").startswith(iso_prefix)
                or slug == search_key
                or slug.startswith(f"{search_key}-")
            ):
                return extract_images_from_item(item, source_tag)
        return None, None

    # 1. 先查日期區間（最多翻 3 頁，防止單日爆 100 筆）
    for page in (1, 2, 3):
        try:
            items = fetch_json(f"{api_url}&page={page}")
        except Exception as e:
            if page == 1:
                return None, f"API 錯誤: {e}"
            break
        if not items:
            break
        urls, status = match_item(items)
        if status is not None:
            return urls, status

    # 2. 備援：日期篩選漏索引時，改用關鍵字 search 查詢
    search_url = (
        f"https://science.nasa.gov/wp-json/wp/v2/image-article"
        f"?search={year}+{month_name}+{day}&per_page=20"
    )
    try:
        search_items = fetch_json(search_url)
    except Exception as e:
        return None, f"search 備援 API 錯誤: {e}"

    urls, status = match_item(search_items, "search備援")
    if status is not None:
        return urls, status

    return None, "API 查無精準日期"

    for page in (1, 2, 3):
        paged_url = f"{api_url}&page={page}"
        try:
            items = fetch_json(paged_url)
        except Exception as e:
            if page == 1:
                return None, f"API 錯誤: {e}"
            break
        if not items:
            break

        for item in items:
            slug = item.get("slug", "")
            if "apod" not in slug.lower():
                continue
            if item.get("date", "").startswith(iso_prefix) or slug == search_key or slug.startswith(f"{search_key}-"):
                html = item.get("content", {}).get("rendered", "")
                # 同時支援 content/dam 與 dynamicimage/assets 兩種 NASA 圖庫路徑
                matches = re.findall(
                    r'https://assets\.science\.nasa\.gov/(?:content/dam|dynamicimage/assets)/science/cds/apod/[^"\'\s<>\\]+',
                    html,
                )
                if matches:
                    cleaned = [m.replace("\\/", "/") for m in matches]
                    img_matches = [
                        m for m in cleaned
                        if re.search(r"\.(jpg|jpeg|png|gif|webp)(\?|$)", m, re.IGNORECASE)
                    ]
                    if img_matches:
                        # 先統一轉換路徑與去除查詢參數，再去重複
                        seen = set()
                        unique_urls = []
                        for m in img_matches:
                            base_url = m.split("?")[0]
                            dyn_url = base_url.replace(
                                "/content/dam/science/cds/apod/",
                                "/dynamicimage/assets/science/cds/apod/",
                            )
                            if dyn_url in seen:
                                continue
                            seen.add(dyn_url)

                            if not base_url.lower().endswith(".gif"):
                                unique_urls.append(f"{dyn_url}?w=1080&fit=clip")
                            else:
                                unique_urls.append(dyn_url)

                        if len(unique_urls) >= 2:
                            return unique_urls[:2], "OK (雙圖)"
                        return unique_urls[:1], "OK"
                return None, f"找到文章但無圖片: {item.get('link')}"

    return None, "API 查無精準日期"

def parse_args():
    parser = argparse.ArgumentParser(description="批次更新 APOD hero 圖片網址")
    parser.add_argument("year", help="年份，例如 2025")
    parser.add_argument("month", nargs="?", help="選填：月份，例如 09（不填則跑該年全部月份）")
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

        # 只處理 hero: 還是指向 apod.nasa.gov 的檔案（含 fap/ 子路徑）
        m_hero = re.search(
            r"^(hero:\s*)(https://apod\.nasa\.gov/apod/(?:fap/)?image/\S+)",
            content,
            re.MULTILINE,
        )
        if not m_hero:
            continue

        old_url = m_hero.group(2)
        urls, status = find_new_image_url(date_str)

        print(f"[{date_str}] {status}")
        print(f"  舊 hero: {old_url}")
        if urls:
            hero_url = urls[0]
            compare_url = urls[1] if len(urls) >= 2 else None

            print(f"  新 hero: {hero_url}")
            if compare_url:
                print(f"  新 hero_compare: {compare_url}")

            if not dry_run:
                new_lines = f"{m_hero.group(1)}{hero_url}"
                if compare_url and not re.search(r"^hero_compare:", content, re.MULTILINE):
                    new_lines += f"\nhero_compare: {compare_url}"
                new_content = content.replace(m_hero.group(0), new_lines, 1)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new_content)
                updated += 1
        else:
            print("  新: (保留原狀)")
            failed.append((date_str, status))

        # 稍微停頓 0.3 秒，避免連續打三年資料被 NASA 伺服器限流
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