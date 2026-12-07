from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

KST = timezone(timedelta(hours=9))

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
}

# 실제 사이트 DOM 점검 후 보정된 선택자
LIST_LINK_SELECTORS = [
    "div.ListForm div.cell a",
    "article a",
    ".post-title a",
    ".entry-title a",
    "h2 a",
    "h3 a",
    "a",
]

CONTENT_SELECTORS = [
    ".article-body",
    ".article",
    "article .entry-content",
    ".entry-content",
    ".view_content",
    ".post-content",
    "article",
]

MAX_BODY_CHARS = 2800


@dataclass
class ClippingPost:
    title: str
    url: str
    body: str
    target_date_label: str


def get_kst_date(date_str: str | None = None) -> datetime:
    if date_str:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return dt.replace(tzinfo=KST)
    return datetime.now(KST)


def build_date_patterns(dt: datetime) -> list[str]:
    return [
        f"{dt.month}월 {dt.day}일",
        f"{dt.month}월 {dt.day:02d}일",
        dt.strftime("%Y-%m-%d"),
        dt.strftime("%Y.%m.%d"),
        dt.strftime("%m.%d"),
        dt.strftime("%m/%d"),
    ]


def _extract_candidate_links(
    soup: BeautifulSoup, base_url: str
) -> list[tuple[str, str]]:
    seen_urls: set[str] = set()
    candidates: list[tuple[str, str]] = []

    for selector in LIST_LINK_SELECTORS:
        elements = soup.select(selector)
        for el in elements:
            title_el = el.select_one(".AB-LF-common")
            title = (title_el or el).get_text(" ", strip=True)
            href = el.get("href", "").strip()
            if (
                not title
                or not href
                or href.startswith("#")
                or href.startswith("javascript:")
            ):
                continue

            full_url = urljoin(base_url, href)
            if full_url in seen_urls or full_url.rstrip("/") == base_url.rstrip("/"):
                continue

            seen_urls.add(full_url)
            candidates.append((title, full_url))

        if candidates:
            break

    return candidates


def find_clipping_post(
    list_url: str,
    target_dt: datetime,
    use_latest: bool = False,
) -> tuple[str | None, str | None]:
    res = requests.get(list_url, headers=DEFAULT_HEADERS, timeout=15)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    candidates = _extract_candidate_links(soup, list_url)
    if not candidates:
        return None, None

    if use_latest:
        for title, url in candidates:
            if "뉴스클리핑" in title or "마케팅" in title:
                return title, url
        return candidates[0]

    patterns = build_date_patterns(target_dt)
    for title, url in candidates:
        if any(pat in title for pat in patterns):
            return title, url

    return None, None


def fetch_post_body(post_url: str) -> str:
    res = requests.get(post_url, headers=DEFAULT_HEADERS, timeout=15)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    content_el = None
    for selector in CONTENT_SELECTORS:
        content_el = soup.select_one(selector)
        if content_el:
            break

    if content_el is None:
        content_el = soup.body or soup

    for tag in content_el.select("script, style, nav, footer, header, aside"):
        tag.decompose()

    raw_lines = [
        line.strip()
        for line in content_el.get_text("\n").splitlines()
        if line.strip()
    ]

    cleaned_lines: list[str] = []
    for line in raw_lines:
        if (
            line == "온라인마케팅 포털, 아이보스"
            or line == "[매일 카톡으로 뉴스보기]"
            or re.match(r"^(https?://)?(www\.)?i-boss\.co\.kr/\S*$", line)
        ):
            continue
        if re.match(r"^\d+\.\s+", line) and cleaned_lines:
            cleaned_lines.append("")
        cleaned_lines.append(line)

    body = "\n".join(cleaned_lines)

    if len(body) > MAX_BODY_CHARS:
        body = body[:MAX_BODY_CHARS] + "\n\n...(중략, 아래 원문 링크에서 전체 확인)"

    return body


def crawl_clipping(
    list_url: str,
    date_str: str | None = None,
    use_latest: bool = False,
) -> ClippingPost | None:
    target_dt = get_kst_date(date_str)
    label = f"{target_dt.month}월 {target_dt.day}일"

    title, post_url = find_clipping_post(list_url, target_dt, use_latest=use_latest)
    if not title or not post_url:
        return None

    body = fetch_post_body(post_url)
    return ClippingPost(
        title=title,
        url=post_url,
        body=body,
        target_date_label=label,
    )
