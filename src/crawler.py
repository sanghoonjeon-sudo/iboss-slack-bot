from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
import re
from urllib.parse import urljoin
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

KST = timezone(timedelta(hours=9))

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
}

REQUEST_TIMEOUT = (20, 30)  # (connect timeout, read timeout)
JINA_READER_PREFIX = "https://r.jina.ai/"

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
    fetch_method: str = "direct"
    full_body: str = ""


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


def _create_session() -> requests.Session:
    """재시도(지수 백오프)가 적용된 HTTP 세션을 생성합니다."""
    session = requests.Session()
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        status=3,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _should_prefer_jina() -> bool:
    """해외 IP가 차단되는 GitHub Actions 환경(프록시 미설정 시)에서는 바로 r.jina.ai를 사용합니다."""
    force_jina = os.environ.get("IBOSS_FORCE_JINA", "").strip().lower()
    if force_jina in {"1", "true", "yes"}:
        return True
    if force_jina in {"0", "false", "no"}:
        return False
    has_proxy = bool(os.environ.get("IBOSS_PROXY_URL", "").strip())
    return os.environ.get("GITHUB_ACTIONS", "").strip().lower() == "true" and not has_proxy


def _fetch_direct(session: requests.Session, url: str) -> str:
    """대상 URL을 직접(또는 IBOSS_PROXY_URL 경유) 요청하여 응답 본문을 반환합니다."""
    proxy_url = os.environ.get("IBOSS_PROXY_URL", "").strip()
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    res = session.get(
        url,
        headers=DEFAULT_HEADERS,
        timeout=REQUEST_TIMEOUT,
        proxies=proxies,
    )
    res.raise_for_status()
    return res.text


def _fetch_via_jina(session: requests.Session, url: str) -> str:
    """직접 연결이 차단/타임아웃될 때 Jina Reader(r.jina.ai)를 통해 최신 마크다운을 조회합니다."""
    jina_url = f"{JINA_READER_PREFIX}{url}"
    res = session.get(
        jina_url,
        headers={
            "User-Agent": DEFAULT_HEADERS["User-Agent"],
            "X-No-Cache": "true",
            "Cache-Control": "no-cache",
        },
        timeout=REQUEST_TIMEOUT,
    )
    res.raise_for_status()
    return res.text


def _extract_candidates_from_jina(
    markdown_text: str, base_url: str
) -> list[tuple[str, str]]:
    """Jina Reader 마크다운 응답에서 뉴스클리핑 게시물 (제목, URL) 목록을 추출합니다."""
    seen_urls: set[str] = set()
    candidates: list[tuple[str, str]] = []

    # 패턴 1: [![Image N: 제목](이미지URL) ...](https://digitalmarketingnews.co.kr/clipping/12345)
    img_link_pattern = re.compile(
        r"\[!\[Image\s+\d+:\s*(.+?)\]\(https?://[^)]+\)[^\n]*?\]\((https?://digitalmarketingnews\.co\.kr/clipping/\d+[^)]*)\)"
    )
    for title, raw_url in img_link_pattern.findall(markdown_text):
        clean_title = title.strip()
        full_url = urljoin(base_url, raw_url.strip())
        if clean_title and full_url not in seen_urls:
            seen_urls.add(full_url)
            candidates.append((clean_title, full_url))

    # 패턴 2: [· 제목](https://digitalmarketingnews.co.kr/clipping/12345)
    text_link_pattern = re.compile(
        r"\[·\s*(.+?)\]\((https?://digitalmarketingnews\.co\.kr/clipping/\d+[^)]*)\)"
    )
    for title, raw_url in text_link_pattern.findall(markdown_text):
        clean_title = title.strip()
        full_url = urljoin(base_url, raw_url.strip())
        if clean_title and not clean_title.startswith("![") and full_url not in seen_urls:
            seen_urls.add(full_url)
            candidates.append((clean_title, full_url))

    return candidates


def _clean_body_lines(
    raw_lines: list[str],
    max_chars: int | None = MAX_BODY_CHARS,
) -> str:
    """추출된 본문 라인에서 불필요한 문구를 제거하고 번호 항목 간 개행을 정리합니다."""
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
    if max_chars is not None and len(body) > max_chars:
        body = body[:max_chars] + "\n\n...(중략, 아래 원문 링크에서 전체 확인)"
    return body


def _extract_body_from_jina(
    markdown_text: str,
    max_chars: int | None = MAX_BODY_CHARS,
) -> str:
    """Jina Reader 마크다운 본문에서 기사 내용만 정제하여 추출합니다."""
    marker = "Markdown Content:"
    content = markdown_text.split(marker, 1)[1] if marker in markdown_text else markdown_text

    raw_lines: list[str] = []
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("![Image") or stripped == "* * *":
            continue
        if stripped.startswith("**") and stripped.endswith("**") and len(stripped) > 4:
            stripped = stripped[2:-2].strip()
        raw_lines.append(stripped)

    return _clean_body_lines(raw_lines, max_chars=max_chars)


def _find_clipping_post_with_method(
    list_url: str,
    target_dt: datetime,
    use_latest: bool = False,
) -> tuple[str | None, str | None, str]:
    session = _create_session()
    candidates: list[tuple[str, str]] = []
    fetch_method = "direct"

    if _should_prefer_jina():
        fetch_method = "r.jina.ai"
        try:
            md_text = _fetch_via_jina(session, list_url)
            candidates = _extract_candidates_from_jina(md_text, list_url)
        except requests.RequestException as exc:
            print(f"[WARN] 목록 Jina 요청 실패({exc}), 직접 요청으로 재시도합니다.")
            fetch_method = "direct"
            html = _fetch_direct(session, list_url)
            soup = BeautifulSoup(html, "html.parser")
            candidates = _extract_candidate_links(soup, list_url)
    else:
        try:
            html = _fetch_direct(session, list_url)
            soup = BeautifulSoup(html, "html.parser")
            candidates = _extract_candidate_links(soup, list_url)
        except requests.RequestException as exc:
            print(f"[WARN] 목록 직접 요청 실패({exc}), 우회 경로(r.jina.ai)로 재시도합니다.")
            fetch_method = "r.jina.ai"
            md_text = _fetch_via_jina(session, list_url)
            candidates = _extract_candidates_from_jina(md_text, list_url)

    if not candidates:
        return None, None, fetch_method

    if use_latest:
        for title, url in candidates:
            if "뉴스클리핑" in title or "마케팅" in title:
                return title, url, fetch_method
        return candidates[0][0], candidates[0][1], fetch_method

    patterns = build_date_patterns(target_dt)
    for title, url in candidates:
        if any(pat in title for pat in patterns):
            return title, url, fetch_method

    return None, None, fetch_method


def find_clipping_post(
    list_url: str,
    target_dt: datetime,
    use_latest: bool = False,
) -> tuple[str | None, str | None]:
    title, url, _ = _find_clipping_post_with_method(
        list_url, target_dt, use_latest=use_latest
    )
    return title, url


def _fetch_post_body_with_method(post_url: str) -> tuple[str, str, str]:
    """(슬랙용 본문, 전체 본문, 수집 방식)을 반환합니다."""
    session = _create_session()

    if _should_prefer_jina():
        try:
            md_text = _fetch_via_jina(session, post_url)
            full_body = _extract_body_from_jina(md_text, max_chars=None)
            slack_body = _extract_body_from_jina(md_text, max_chars=MAX_BODY_CHARS)
            return slack_body, full_body, "r.jina.ai"
        except requests.RequestException as exc:
            print(f"[WARN] 본문 Jina 요청 실패({exc}), 직접 요청으로 재시도합니다.")
            html = _fetch_direct(session, post_url)
    else:
        try:
            html = _fetch_direct(session, post_url)
        except requests.RequestException as exc:
            print(f"[WARN] 본문 직접 요청 실패({exc}), 우회 경로(r.jina.ai)로 재시도합니다.")
            md_text = _fetch_via_jina(session, post_url)
            full_body = _extract_body_from_jina(md_text, max_chars=None)
            slack_body = _extract_body_from_jina(md_text, max_chars=MAX_BODY_CHARS)
            return slack_body, full_body, "r.jina.ai"

    soup = BeautifulSoup(html, "html.parser")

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

    full_body = _clean_body_lines(raw_lines, max_chars=None)
    slack_body = _clean_body_lines(raw_lines, max_chars=MAX_BODY_CHARS)
    return slack_body, full_body, "direct"


def fetch_post_body(post_url: str) -> str:
    slack_body, _, _ = _fetch_post_body_with_method(post_url)
    return slack_body


def crawl_clipping(
    list_url: str,
    date_str: str | None = None,
    use_latest: bool = False,
) -> ClippingPost | None:
    target_dt = get_kst_date(date_str)
    label = f"{target_dt.month}월 {target_dt.day}일"

    title, post_url, list_method = _find_clipping_post_with_method(
        list_url, target_dt, use_latest=use_latest
    )
    if not title or not post_url:
        return None

    slack_body, full_body, body_method = _fetch_post_body_with_method(post_url)
    fetch_method = (
        "direct"
        if list_method == "direct" and body_method == "direct"
        else "r.jina.ai"
    )
    return ClippingPost(
        title=title,
        url=post_url,
        body=slack_body,
        target_date_label=label,
        fetch_method=fetch_method,
        full_body=full_body,
    )
