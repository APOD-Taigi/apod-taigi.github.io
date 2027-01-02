import requests
from bs4 import BeautifulSoup
import re
import os
import sys
from datetime import datetime
from urllib.parse import urljoin, urlsplit, urlunsplit
from markdownify import markdownify as mdify

SOURCE_MAP = {
    "Image Credit": "影像來源",
    "Video Credit": "影片來源",
    "Illustration Credit": "插圖來源",
    "Credit": "來源",
}

IP_RIGHT_MAP = {
    "Copyright": "版權",
    "License": "許可",
    "Processing": "處理",
}


def fetch_apod_html(url):
    # 舊網址 apod.nasa.gov/apod/apYYMMDD.html 會轉址到新的 science.nasa.gov 文章
    res = requests.get(url, timeout=30)
    res.raise_for_status()
    return res.text, res.url


def find_article_url(yyyymmdd):
    # 近期文章不再有舊網址轉址，改用 WordPress REST API 依 slug 前綴查詢
    d = datetime.strptime(yyyymmdd, "%Y%m%d")
    prefix = f"apod-{d.year}-{d.strftime('%B').lower()}-{d.day}-"
    res = requests.get(
        "https://science.nasa.gov/wp-json/wp/v2/image-article",
        params={"search": prefix.rstrip("-"), "per_page": 20, "_fields": "slug,link"},
        timeout=30,
    )
    res.raise_for_status()
    for item in res.json():
        if item["slug"].startswith(prefix):
            return item["link"]
    return None


def ref_key(text):
    return re.sub(r'\W+', '_', text).strip('_')


def translate_label(text):
    text = text.strip().rstrip(':').strip()
    for k, v in {**SOURCE_MAP, **IP_RIGHT_MAP}.items():
        text = re.sub(rf'\b{k}\b', v, text)
    return text.replace("&", "kah")


def normalize_href(raw_href, base_url):
    """統一處理 mailto: 的 at/dot 還原與相對網址轉換。"""
    raw_href = raw_href.strip()
    if raw_href.lower().startswith("mailto:"):
        addr = raw_href[7:]
        addr = re.sub(r'\s+at\s+', '@', addr, flags=re.IGNORECASE)
        addr = re.sub(r'\s+dot\s+', '.', addr, flags=re.IGNORECASE)
        addr = re.sub(r'\s+', '', addr)
        return f"mailto:{addr}"
    return urljoin(base_url, raw_href)


def parse_credit(hero, base_url):
    """回傳 (credit 行, refs dict)。"""
    refs = {}
    for tr in hero.select("tr"):
        th, td = tr.find("th"), tr.find("td")
        if not th or not td or not th.get_text(strip=True).lower().startswith("credit"):
            continue
        th_label = th.get_text(strip=True)
        has_label = td.find(["strong", "b"]) is not None
        for strong in td.find_all(["strong", "b"]):
            strong.replace_with(f"{translate_label(strong.get_text())}: ")
        for a in td.find_all("a"):
            text = a.get_text(strip=True)
            if not text or not a.get("href"):
                continue
            key = ref_key(text)
            href = normalize_href(a["href"], base_url)
            refs.setdefault(key, href)
            a.replace_with(f"[{text}][{key}]")
        body = re.sub(r'\s+', ' ', td.get_text(" ", strip=True))
        body = re.sub(r'\s+([,:])', r'\1', body)
        m = re.match(r'^((?:Image|Video|Illustration) Credit(?:\s*&\s*\w+)?):\s*', body)
        if m:  # 標籤是純文字而非標籤元素
            body = f"{translate_label(m.group(1))}: {body[m.end():]}"
        elif not has_label:
            body = f"{translate_label(th_label)}: {body}"
        return body, refs
    return "", refs


def parse_apod(html, page_url):
    soup = BeautifulSoup(html, "html.parser")
    hero = soup.select_one(".hds-media-detail-hero") or soup

    # 1. 標題：首頁有 <h2>；文章頁從 <title> 解析，支援兩種常見格式：
    #    - APOD: 2025 October 5 - 標題 - NASA Science
    #    - APOD - 2027 January 1: 標題 - NASA Science
    h2 = hero.find("h2")
    if h2 and h2.get_text(strip=True):
        title = h2.get_text(strip=True)
    else:
        raw = soup.title.get_text(strip=True) if soup.title else ""
        m = re.match(
            r'^APOD\s*[:\-–—]\s*\d{4}\s+\w+\s+\d{1,2}\s*[:\-–—]\s*(.*?)\s*[-–—]\s*NASA Science$',
            raw,
        )
        if m:
            title = m.group(1).strip()
        else:
            # 保底：去掉開頭的 APOD 日期前綴與結尾的 - NASA Science
            title = re.sub(r'^APOD\s*[:\-–—]\s*\d{4}\s+\w+\s+\d{1,2}\s*[:\-–—]\s*', '', raw)
            title = re.sub(r'\s*[-–—]\s*NASA Science$', '', title).strip()

    # 2. 日期
    page_date = None
    for tr in hero.select("tr"):
        if tr.th and tr.td and tr.th.get_text(strip=True).lower() == "date":
            try:
                page_date = datetime.strptime(tr.td.get_text(strip=True), "%B %d, %Y")
            except ValueError:
                pass

    # 3. 圖片/影片（支援單圖、雙圖 hover 偵測、YouTube 標準觀看網址）
    media = hero.select_one(".media-detail-hero__media") or hero
    img_urls, video_url = [], ""
    iframe = media.find("iframe")
    if iframe and re.search(r'youtu|vimeo', iframe.get("src", "")):
        raw_video_url = iframe["src"]
        # 去掉 ?feature=oembed 之類的查詢參數
        video_url = urlunsplit(urlsplit(raw_video_url)._replace(query=""))
        # 如果是 YouTube /embed/ 格式，統一轉成標準觀看網址
        m = re.search(r'youtube(?:-nocookie)?\.com/embed/([^/?]+)', video_url)
        if m:
            video_url = f"https://www.youtube.com/watch?v={m.group(1)}"
    else:
        for a in media.find_all("a", href=True):
            if re.search(r'youtu\.?be|vimeo', a["href"]):
                video_url = a["href"]
                break

    for img in media.find_all("img"):
        src = img.get("src") or img.get("data-src")
        if not src:
            continue
        parts = urlsplit(urljoin(page_url, src))
        if parts.path.lower().endswith(".gif"):
            url_clean = urlunsplit(parts._replace(query=""))
        else:
            url_clean = urlunsplit(parts._replace(query="w=1080&fit=clip"))
        if url_clean not in img_urls:
            img_urls.append(url_clean)

    # 第一張當作主圖 img_url，第二張當作比較圖 img_compare
    img_url = img_urls[0] if img_urls else ""
    img_compare = img_urls[1] if len(img_urls) > 1 else ""

    # 4. Credit
    credit_md, credit_refs = parse_credit(hero, page_url)

    # 5. Explanation
    explanation_md, explanation_refs = "", ""
    desc = hero.select_one(".media-detail-hero__description")
    if desc:
        strong = desc.find("strong")
        if strong and "Explanation" in strong.get_text():
            strong.extract()
        # 第一個 <br> 之後是 Your Sky Surprise、Tomorrow's picture 等，不屬於 Explanation
        br = desc.find("br")
        if br:
            for node in list(br.next_siblings):
                node.extract()
            br.extract()

        # 直接用 BeautifulSoup 把 <a> 轉成 [text][key]，完全避開網址內括號的問題
        refs = {}
        for a in desc.find_all("a", href=True):
            text = a.get_text(" ", strip=True)
            if not text:
                continue
            key = ref_key(text)
            href = normalize_href(a["href"], page_url)
            refs.setdefault(key, href)
            a.replace_with(f"[{text}][{key}]")

        explanation_md = mdify(desc.decode_contents(), heading_style="ATX").strip()
        explanation_md = explanation_md.replace(r"\_", "_")

        for key, url in credit_refs.items():
            refs.setdefault(key, url)
        for key, url in refs.items():
            explanation_refs += f'[{key}]: {url}\n'

    return {
        "title": title,
        "date": page_date,
        "page_url": page_url,
        "img_url": img_url,
        "img_compare": img_compare,
        "video_url": video_url,
        "credit": credit_md,
        "explanation": explanation_md,
        "explanation_refs": explanation_refs,
        "special_notice": "",
    }


def get_date_from_url(url):
    # 例如 ap250619.html -> 2025/06, 20250619, 19
    m = re.search(r'ap(\d{2})(\d{2})(\d{2})\.html', url)
    if not m:
        return None, None, None
    year = int(m.group(1))
    year += 2000 if year < 50 else 1900
    month = m.group(2)
    day = m.group(3)
    yyyymmdd = f"{year}{month}{day}"
    return f"{year}/{month}", yyyymmdd, day


def merge_lines(text):
    # 先把多個空行保留為段落分隔
    paragraphs = re.split(r'\n\s*\n', text)
    out = []
    for p in paragraphs:
        single = re.sub(r'\s+', ' ', p).strip()
        if not single:
            continue
        # 只在 . ? !（或它們後面接了引號/括號）之後的「空白」處切開，不吃掉標點與括號
        sentences = re.split(
            r'(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bSt)(?<!\bvs)(?<!\be\.g)(?<!\bi\.e)(?<!\bU\.S)(?<!\bNo)(?:(?<=[.?!])|(?<=[.?!]["\')\]\u201d\u2019]))\s+',
            single,
        )
        out.extend(s.strip() for s in sentences if s.strip())
    return '\n'.join(out)


def to_markdown(data, date_str, yyyymmdd, day):
    template_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apod_taigi_template.md")
    with open(template_path, encoding="utf-8") as f:
        template = f.read()
    publishdate = f"{date_str.replace('/', '-')}-{day}T11:45:00+0800"
    apod_url = data.get("page_url") or f"https://apod.nasa.gov/apod/ap{yyyymmdd[2:]}.html"
    print(f"APOD 網址: {apod_url}")
    print(f"credit for md: {data['credit']}")

    md = template.format(
        title=data['title'],
        date=f"{date_str.replace('/', '-')}-{day}",
        publishdate=publishdate,
        hero=data['video_url'] or data['img_url'],
        url=apod_url,
        credit=data['credit'],
        english="",
        special_notice=data.get("special_notice", ""),
    )

    # 非影片且有第二張圖（hover 比較圖）時，自動在 hero: 下一行補上 hero_compare:
    if not data.get("video_url") and data.get("img_compare"):
        md = re.sub(
            r"^(hero:\s*.+)$",
            rf"\1\nhero_compare: {data['img_compare']}",
            md,
            count=1,
            flags=re.MULTILINE,
        )
        print(f"偵測到雙圖 hover，已加入 hero_compare: {data['img_compare']}")

    # 將 explanation 內容插入 ## [英文] 與 ## [English] 段落下，refs 放在文章最後
    out = []
    inserted_hanlo = False
    inserted_english = False

    for line in md.splitlines():
        out.append(line)
        if not inserted_hanlo and line.strip().startswith("## [英文]"):
            out.append("")
            if data['explanation']:
                hanlo_text = data['explanation']
                hanlo_text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', hanlo_text)
                hanlo_text = re.sub(r'\[([^\]]+)\]\[[^\]]+\]', r'\1', hanlo_text)
                hanlo_text = re.sub(r'<a [^>]*>(.*?)</a>', r'\1', hanlo_text)
                out.append(merge_lines(hanlo_text))
            inserted_hanlo = True
        if not inserted_english and line.strip().startswith("## [English]"):
            out.append("")
            if data['explanation']:
                out.append(merge_lines(data['explanation']))
            inserted_english = True
    if data.get("explanation_refs"):
        out.append("")
        out.append(data["explanation_refs"].rstrip())
    return "\n".join(out)


def save_markdown(md, date_path, yyyymmdd):
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    outdir = os.path.join(project_root, "content", "daily", date_path)
    os.makedirs(outdir, exist_ok=True)
    outfile = os.path.join(outdir, f"{yyyymmdd}.md")
    if os.path.exists(outfile):
        ans = input(f"{outfile} 已存在，是否要覆蓋？(y/N): ").strip().lower()
        if ans != "y":
            print("已取消儲存。")
            return
    with open(outfile, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"已儲存 {outfile}")


if __name__ == "__main__":
    # 可帶參數 YYYYMMDD 或 YYMMDD，否則詢問
    arg = sys.argv[1] if len(sys.argv) > 1 else input("請輸入 APOD 日期 6 碼（如 250619）：").strip()
    if re.match(r'^\d{8}$', arg):
        arg = arg[2:]
    if not re.match(r'^\d{6}$', arg):
        print("格式錯誤，請輸入 6 碼（YYMMDD）或 8 碼（YYYYMMDD）數字")
        sys.exit(1)

    url = f"https://apod.nasa.gov/apod/ap{arg}.html"
    print(f"正在抓取 {url} ...")
    html, final_url = fetch_apod_html(url)
    print(f"轉址後：{final_url}")
    data = parse_apod(html, final_url)
    date_path, yyyymmdd, day = get_date_from_url(url)
    if not date_path:
        print("網址格式錯誤")
        sys.exit(1)

    # 舊網址轉到首頁（抓不到日期，或日期對不上）時，改用 API 找該日文章並重抓內文
    if not data["date"] or data["date"].strftime("%Y%m%d") != yyyymmdd:
        article_url = find_article_url(yyyymmdd)
        if not article_url:
            print(f"找不到 {yyyymmdd} 的文章，已中止。")
            sys.exit(1)
        print(f"改用文章網址並重新抓取：{article_url}")
        html, final_url = fetch_apod_html(article_url)
        data = parse_apod(html, final_url)

    md = to_markdown(data, date_path, yyyymmdd, day)
    save_markdown(md, date_path, yyyymmdd)