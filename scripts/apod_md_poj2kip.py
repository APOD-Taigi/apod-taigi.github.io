#!/usr/bin/env python3
"""
finalize_apod.py - APOD 台文文章定稿輔助腳本
用法: python finalize_apod.py content/daily/2026/12/20261227.md
"""

import re
import sys
import unicodedata
from pathlib import Path

# 組合用調符：二(\u0301)、三(\u0300)、五(\u0302)、七(\u0304)、八(\u030d)、六(\u0306)、九(\u030b)
TONES = r"[\u0300\u0301\u0302\u0304\u030d\u0306\u030b]"


def poj_to_kip(text: str) -> str:
    """將 POJ（白話字）轉換為 KIP（台羅），含雙母音調符移位。"""
    # 1. NFD 拆解，讓母音與調符分開
    s = unicodedata.normalize("NFD", text)

    # 2. 聲母替換 (Chh → Tsh, Ch → Ts)
    s = s.replace("Chh", "Tsh").replace("chh", "tsh").replace("CHH", "TSH")
    s = s.replace("Ch", "Ts").replace("ch", "ts").replace("CH", "TS")

    # 3. o͘ (POJ 右上點 \u0358) → oo，調符留在第一個 o 上
    #    例: hō͘ → hōo, ò͘ → òo
    s = re.sub(rf"([Oo])({TONES}?)\u0358", r"\1\2o", s)
    s = re.sub(rf"([Oo])\u0358({TONES}?)", r"\1\2o", s)

    # 4. 調符移位 + oa/oe → ua/ue
    #    POJ: 調符標在 o 上 (óe, ōe, óa, ōa...)
    #    KIP: 調符移到第二個母音 (ué, uē, uá, uā...)
    s = re.sub(
        rf"([Oo])({TONES})([aeAE])",
        lambda m: ("U" if m.group(1).isupper() else "u") + m.group(3) + m.group(2),
        s,
    )
    #    無調符的 oa / oe → ua / ue
    s = re.sub(
        r"([Oo])([aeAE])",
        lambda m: ("U" if m.group(1).isupper() else "u") + m.group(2),
        s,
    )

    # 5. ui / iu 調符位置調整
    #    POJ: úi, ùi, ūi → KIP: uí, uì, uī
    s = re.sub(rf"([Uu])({TONES})([Ii])", r"\1\3\2", s)
    #    POJ: íu, ìu → KIP: iú, iù
    s = re.sub(rf"([Ii])({TONES})([Uu])", r"\1\3\2", s)

    # 6. ek / eng → ik / ing
    s = re.sub(rf"([Ee])({TONES}?)(k|ng)\b", r"i\2\3", s)
    s = re.sub(rf"([Ee])({TONES}?)(K|NG|Ng)\b", r"I\2\3", s)

    # 7. 鼻化音 ⁿ → nn
    s = s.replace("ⁿ", "nn").replace("ᴺ", "NN")

    # 重新組合成 NFC
    return unicodedata.normalize("NFC", s)


def fix_mailto(text: str) -> tuple[str, int]:
    """還原 mailto: 裡殘留的 at / dot 空白寫法。"""
    count = 0

    def _repl(match):
        nonlocal count
        count += 1
        prefix = match.group(1)
        addr = match.group(2)
        addr = re.sub(r"\s+at\s+", "@", addr, flags=re.IGNORECASE)
        addr = re.sub(r"\s+dot\s+", ".", addr, flags=re.IGNORECASE)
        addr = re.sub(r"\s+", "", addr)
        return f"{prefix}{addr}"

    new_text = re.sub(
        r"(mailto:)([^\n\]]+?\s+at\s+[^\n\]]+)",
        _repl,
        text,
        flags=re.IGNORECASE,
    )
    return new_text, count


def finalize_file(file_path: Path):
    if not file_path.exists():
        print(f"[錯誤] 找不到檔案: {file_path}")
        sys.exit(1)

    content = file_path.read_text(encoding="utf-8")
    original = content

    # 1. 修正殘留的 mailto:
    content, mailto_fixed = fix_mailto(content)
    if mailto_fixed:
        print(f"[修正] 已還原 {mailto_fixed} 個 mailto: 連結")

    # 2. 將 ## [漢羅] 標題同步回 frontmatter title:
    hanlo_title_match = re.search(r"^## \[漢羅\]\s+(.+)$", content, flags=re.MULTILINE)
    if hanlo_title_match:
        hanlo_title = hanlo_title_match.group(1).strip()
        content, n = re.subn(
            r"^title:\s*.+$",
            f"title: {hanlo_title}",
            content,
            count=1,
            flags=re.MULTILINE,
        )
        if n:
            print(f"[同步] frontmatter title → {hanlo_title}")

    # 3. 由 ## [POJ] 自動產生並覆蓋 ## [KIP]
    poj_pattern = re.compile(
        r"(^## \[POJ\]\s*(.+?)\n)(.*?)(?=^## \[KIP\]|\Z)",
        flags=re.MULTILINE | re.DOTALL,
    )
    poj_match = poj_pattern.search(content)
    if poj_match:
        poj_title = poj_match.group(2).strip()
        poj_body = poj_match.group(3)

        kip_title = poj_to_kip(poj_title)
        kip_body = poj_to_kip(poj_body)
        new_kip_block = f"## [KIP] {kip_title}\n{kip_body}"

        kip_pattern = re.compile(
            r"^## \[KIP\].*?(?=^## \[English\]|^## 詞彙學習|\Z)",
            flags=re.MULTILINE | re.DOTALL,
        )
        if kip_pattern.search(content):
            content = kip_pattern.sub(new_kip_block, content, count=1)
            print("[更新] 已由 ## [POJ] 自動重新產生 ## [KIP]")
        else:
            print("[警告] 檔案中找不到 ## [KIP] 區塊，略過自動更新")
    else:
        print("[警告] 檔案中找不到 ## [POJ] 區塊")

    # 4. 寫回檔案
    if content != original:
        file_path.write_text(content, encoding="utf-8")
        print(f"[完成] 已寫入更新: {file_path}")
    else:
        print("[完成] 檔案沒有需要自動修改的地方")


def resolve_target_path(arg: str) -> Path:
    """將 8 碼/6 碼日期轉成對應的 markdown 路徑，或直接回傳檔案路徑。"""
    s = arg.strip()
    if re.fullmatch(r"\d{6}", s):
        s = ("20" if int(s[:2]) < 50 else "19") + s
    if re.fullmatch(r"\d{8}", s):
        year, month = s[:4], s[4:6]
        project_root = Path(__file__).resolve().parent.parent
        return project_root / "content" / "daily" / year / month / f"{s}.md"
    return Path(s)


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else input("請輸入 APOD 日期（如 20261226 或 261226）或檔案路徑：").strip()
    if not arg:
        print("未輸入日期或檔案路徑，已中止。")
        sys.exit(1)
    finalize_file(resolve_target_path(arg))