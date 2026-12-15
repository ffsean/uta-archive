"""移植自 notebook_cells/cell00_timeline_scanner.py 的時間軸解析器。

不依賴 Google/YouTube API；呼叫端負責取得留言與影片描述。
"""
from __future__ import annotations

import re
from typing import Any

# 與原始 cell00 TIME_LINE 保持一致：編號前綴、可選方括號、開始/結束時間。
TIME_LINE = re.compile(
    r'^(?:(?:\[\d{1,3}\]\s*)|(?:\d{1,3}\.\s+)|'
    r'(?:\d{1,3}\)\s+)|(?:\(\d{1,3}\)\s+))?'
    r'(?:\[\s*)?'
    r'(\d{1,3}:\d{2}(?::\d{2})?)'
    r'(?:\s*\])?'
    r'(?:\s*[-〜～ー]\s*(\d{1,3}:\d{2}(?::\d{2})?))?'
    r'\s+(.+)$'
)

DESCRIPTION_FILTER_PATTERNS = [
    r"https?://", r"www\.", r"twitter\.com", r"x\.com", r"discord",
    r"fanbox", r"booth", r"streamlabs", r"paypal", r"membership",
    r"member", r"superchat", r"チャンネル登録", r"高評価", r"フォロー",
    r"RT", r"拡散", r"配信ルール", r"お願い", r"お知らせ", r"グッズ", r"SNS",
]

SETLIST_STOP_PATTERNS = [
    r"[ \t　\r\n]*提供[：:]*XING\s*INC\.",
    r"[ \t　\r\n]*〇[ \t　\r\n\(（]*お借りした音源",
    r"[ \t　\r\n]*お借りした音源",
    r"[ \t　\r\n]*本配信のカラオケ音源は.*?利用しています。",
    r"[ \t　\r\n]*カラオケ音源は.*?利用許諾",
    r"[ \t　\r\n]*┈┈┈┈┈┈", r"[ \t　\r\n]*――――――",
    r"[ \t　\r\n]*※本配信", r"提供：XING INC\.", r"〇\(お借りした音源。",
    r"┈┈┈┈┈┈", r"本コンテンツの", r"お借りした音源", r"〇お借りした音源",
    r"コピペ用弾幕➸🐠🌓✨🐠🌓✨",
    r"本配信のカラオケ音源は、以下の通り利用許諾を得て利用しています。",
    r"カラオケ音源は.*利用許諾",
]


def parse_time_to_seconds(value: str) -> int | None:
    """將 M:SS 或 H:MM:SS 轉為秒；不合法時間回傳 None。"""
    if not isinstance(value, str):
        return None
    parts = value.strip().split(":")
    if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts):
        return None
    nums = [int(p) for p in parts]
    if len(nums) == 2:
        minutes, seconds = nums
        if seconds >= 60:
            return None
        return minutes * 60 + seconds
    hours, minutes, seconds = nums
    if minutes >= 60 or seconds >= 60:
        return None
    return hours * 3600 + minutes * 60 + seconds


def parse_time_line(line: str) -> dict[str, Any] | None:
    """解析單行時間軸，回傳 start/end/content；不符合格式回傳 None。"""
    if not isinstance(line, str):
        return None
    match = TIME_LINE.match(line.strip())
    if not match:
        return None
    start, end, content = match.group(1), match.group(2), match.group(3)
    if parse_time_to_seconds(start) is None:
        return None
    if end is not None and parse_time_to_seconds(end) is None:
        return None
    if end is not None and parse_time_to_seconds(end) < parse_time_to_seconds(start):
        return None
    return {"start": start, "end": end or "", "content": content.strip()}


def parse_comment(comment_text: str, username: str = "", *, min_timestamps: int = 3) -> list[dict[str, str]]:
    """解析單則留言；只有有效時間軸行數達 min_timestamps 才回傳。

    去重沿用原始程式的 (start timestamp, content) 組合，同一留言內去重。
    """
    if not isinstance(comment_text, str) or min_timestamps < 1:
        return []
    parsed: list[dict[str, str]] = []
    for line in comment_text.splitlines():
        item = parse_time_line(line)
        if item:
            parsed.append(item)
    if len(parsed) < min_timestamps:
        return []
    results: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in parsed:
        key = (item["start"], item["content"])
        if key in seen:
            continue
        seen.add(key)
        results.append({
            "timestamp": item["start"],
            "end_timestamp": item["end"],
            "content": item["content"],
            "username": username,
        })
    return results


def parse_comments(comments: list[dict[str, Any]], *, min_timestamps: int = 3) -> list[dict[str, str]]:
    """解析多則留言並跨留言去重。輸入欄位接受 text 或 textDisplay。"""
    results: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for comment in comments or []:
        if not isinstance(comment, dict):
            continue
        text = comment.get("text", comment.get("textDisplay", ""))
        username = str(comment.get("username", comment.get("authorDisplayName", "")) or "")
        for row in parse_comment(text, username, min_timestamps=min_timestamps):
            key = (row["timestamp"], row["content"])
            if key in seen:
                continue
            seen.add(key)
            results.append(row)
    return results


def extract_setlist_from_description(description: str) -> str:
    """依原始 cell00 規則，擷取 Setlist/セットリスト 標題後的內容。"""
    if not isinstance(description, str) or not description:
        return ""
    match = re.search(r"(セットリスト|[Ss]etlist)[\s：:-]+([\s\S]*?)(?=\n\n|\Z)", description)
    if not match:
        return ""
    text = match.group(2).strip()
    for pattern in SETLIST_STOP_PATTERNS:
        stop = re.search(pattern, text, re.MULTILINE | re.IGNORECASE)
        if stop:
            text = text[:stop.start()].strip()
            break
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def looks_like_song_line(line: str) -> bool:
    """沿用原始程式的歌曲行候選判斷。"""
    if not isinstance(line, str) or len(line) < 2:
        return False
    patterns = [r"^\d{1,3}:\d{2}", r"^\[\d+\]", r"^\d+\.", r"^\d+\)",
                r"^(♪|♫|♬)", r".+\s*[/／]\s*.+", r".+\s*-\s*.+", r"^\d+\.\s*\S+"]
    return any(re.search(pattern, line) for pattern in patterns)


def clean_and_filter_setlist(setlist_text: str) -> str:
    """沿用原始描述雜訊過濾規則。"""
    if not isinstance(setlist_text, str) or not setlist_text:
        return ""
    cleaned = []
    for raw_line in setlist_text.splitlines():
        line = raw_line.strip()
        if not line or len(line) < 2 or line.isdigit():
            continue
        if any(re.search(pattern, line, re.IGNORECASE) for pattern in DESCRIPTION_FILTER_PATTERNS):
            continue
        cleaned.append(line)
    return "\n".join(cleaned)


def parse_description(description: str) -> list[dict[str, str]]:
    """解析影片描述中的 Setlist，回傳歌曲行候選。

    描述原始格式通常沒有時間戳，因此 timestamp/end_timestamp 留空；
    只保留符合原始 looks_like_song_line 判斷的行，不推測歌曲或歌手。
    """
    raw = extract_setlist_from_description(description)
    cleaned = clean_and_filter_setlist(raw)
    rows = []
    for line in cleaned.splitlines():
        parsed = parse_time_line(line)
        if parsed:
            rows.append({"timestamp": parsed["start"], "end_timestamp": parsed["end"], "content": parsed["content"]})
        elif looks_like_song_line(line):
            rows.append({"timestamp": "", "end_timestamp": "", "content": line})
    return rows
