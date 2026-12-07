# SPEC: 아이보스 마케팅 뉴스클리핑 크롤러 + 슬랙 웹훅 발송 + 구글 시트 로깅 봇

## 1. 프로젝트 목표

* **수집 대상:** 아이보스 디지털마케팅뉴스 뉴스클리핑 (`https://digitalmarketingnews.co.kr/clipping/`)
* **발송 방식:** Slack Incoming Webhook URL로 Block Kit 메시지 직접 전송 (`src/slack_sender.py`)
* **데이터 적재:** 실행 결과를 구글 스프레드시트 `raw` 탭에 자동 기록
  * 대상 시트: `https://docs.google.com/spreadsheets/d/1M_Zgiwyom8royM13xig2GilgvQOfz8g8RwttHva8Ono/edit?gid=0#gid=0`
  * 컬럼 구성: `일시` / `크롤링 여부` / `전송 여부` / `본문`
  * *(참고: 현재 Google Sheets API 미활성화 상태이므로, 인증 정보 미설정 시 에러 없이 시트 적재만 건너뛰고 슬랙 발송이 정상 동작하도록 구현)*
* **실행 주기:** 평일(월~금) 오전 9시 30분(KST) GitHub Actions 자동 실행 (`workflow_dispatch` 수동 테스트 포함)

---

## 2. 안티그래비티 IDE 에이전트 실행 지시서 (Step-by-Step)

에이전트는 아래 순서대로 작업을 수행하고, 각 단계의 실행 결과를 보고할 것.

1. **프로젝트 파일 일괄 생성:** 아래 `3. 폴더 구조` 및 `4. 파일별 전체 코드`에 명시된 모든 디렉터리와 파일을 그대로 생성한다.
2. **가상환경 및 패키지 설치:** 프로젝트 루트에 Python `.venv` 가상환경을 생성하고 `requirements.txt` 패키지를 설치한다.
3. **1차 크롤러 검증 (`--latest --dry-run`):**
   * `python -m src.main --latest --dry-run` 명령을 실행해 실제 사이트에서 최신 뉴스클리핑 제목, URL, 본문이 정상 추출되고, 슬랙 Block Kit 페이로드 및 구글 시트 적재 예정 행(Row)이 출력되는지 확인한다.
4. **실제 DOM 기반 선택자 자동 보정:**
   * 3단계 실행 결과에서 게시물을 못 찾거나, 본문이 비어 있거나, 네비게이션/메뉴/푸터 노이즈가 섞여 나오면 실제 HTML 응답 구조를 점검한다.
   * 확인된 DOM 구조에 맞게 `src/crawler.py`의 `LIST_LINK_SELECTORS`, `CONTENT_SELECTORS` 및 불필요 요소 제거 로직을 보정한다.
   * 만약 정적 HTML(`requests`)로 목록/본문이 로드되지 않는 동적(JS/AJAX) 구조라면, 네트워크 JSON API 엔드포인트를 찾거나 `playwright` 기반으로 전환 방안을 제안한다.
   * 보정 후 `python -m src.main --latest --dry-run`을 다시 실행해 깔끔한 출력 결과를 확인한다.
5. **슬랙 실발송 테스트 대기 & 구글 시트 API 세팅 안내:**
   * 4단계 완료 후 작업을 일시 정지하고 사용자에게 파싱 결과를 보고한다.
   * 사용자가 `.env`에 `SLACK_WEBHOOK_URL`을 입력하고 승인하면 `python -m src.main --latest`로 슬랙 실제 발송을 테스트한다. *(이 시점에는 구글 시트 인증이 없으므로 시트 로깅은 자동 스킵됨)*
   * 이후 사용자가 요청하면 Google Cloud Console에서 **Google Sheets API 활성화 → 서비스 계정 생성 및 JSON 키 발급 → 스프레드시트 편집자 공유** 절차를 단계별로 안내하고 `service_account.json` 연동까지 마무리한다.

---

## 3. 폴더 구조

```text
iboss-slack-bot/
├── .github/
│   └── workflows/
│       └── iboss_clipping.yml
├── src/
│   ├── __init__.py
│   ├── crawler.py          # 아이보스 웹 크롤러
│   ├── slack_sender.py     # Slack Incoming Webhook 발송기 (Block Kit)
│   ├── sheets_logger.py    # 구글 스프레드시트 raw 탭 로거
│   └── main.py             # 실행 진입점 (CLI 옵션 포함)
├── .env.example
├── .gitignore
├── requirements.txt
└── SPEC.md
```

---

## 4. 파일별 전체 코드

### `requirements.txt`

```text
requests>=2.32.0
beautifulsoup4>=4.12.0
python-dotenv>=1.0.1
gspread>=6.1.0
google-auth>=2.35.0
```

### `.env.example`

```env
# 1. 크롤링 대상
IBOSS_LIST_URL=https://digitalmarketingnews.co.kr/clipping/

# 2. Slack Incoming Webhook URL (실제 URL은 .env 및 GitHub Secrets에만 입력, 커밋 금지)
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/YOUR/WEBHOOK/URL

# 3. 구글 스프레드시트 로깅 설정
GOOGLE_SHEET_URL=https://docs.google.com/spreadsheets/d/1M_Zgiwyom8royM13xig2GilgvQOfz8g8RwttHva8Ono/edit?gid=0#gid=0
GOOGLE_SHEET_TAB=raw

# 로컬 개발 시 서비스 계정 JSON 파일 경로 (Sheets API 활성화 후 발급)
GOOGLE_SERVICE_ACCOUNT_FILE=./service_account.json
# GitHub Actions 등 환경변수 주입 시 JSON 문자열 그대로 입력
GOOGLE_SERVICE_ACCOUNT_JSON=
```

### `.gitignore`

```text
.env
service_account.json
__pycache__/
*.pyc
.venv/
```

### `src/__init__.py`

```python
```

### `src/crawler.py`

```python
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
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

# 실제 사이트 DOM 점검 후 필요 시 선택자 보정
LIST_LINK_SELECTORS = [
    "article a",
    ".post-title a",
    ".entry-title a",
    "h2 a",
    "h3 a",
    "a",
]

CONTENT_SELECTORS = [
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
            title = el.get_text(" ", strip=True)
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

    lines = [
        line.strip()
        for line in content_el.get_text("\n").splitlines()
        if line.strip()
    ]
    body = "\n".join(lines)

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
```

### `src/slack_sender.py`

```python
from __future__ import annotations

import os
from typing import Any
import requests

from src.crawler import ClippingPost


def build_slack_payload(post: ClippingPost) -> dict[str, Any]:
    return {
        "text": f"📰 {post.target_date_label} 아이보스 마케팅 뉴스클리핑 - {post.title}",
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"📰 {post.target_date_label} 아이보스 마케팅 뉴스클리핑",
                },
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*{post.title}*\n\n{post.body}",
                },
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "원문 전체 보기"},
                        "url": post.url,
                        "style": "primary",
                    }
                ],
            },
        ],
    }


def send_clipping_to_slack(post: ClippingPost) -> None:
    webhook_url = os.environ.get("SLACK_WEBHOOK_URL", "").strip()
    if not webhook_url:
        raise RuntimeError(
            "SLACK_WEBHOOK_URL 환경변수가 설정되지 않았습니다. .env 또는 GitHub Secrets를 확인하세요."
        )

    payload = build_slack_payload(post)
    res = requests.post(webhook_url, json=payload, timeout=15)
    res.raise_for_status()
```

### `src/sheets_logger.py`

```python
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import gspread
from google.oauth2.service_account import Credentials

KST = timezone(timedelta(hours=9))
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
HEADERS = ["일시", "크롤링 여부", "전송 여부", "본문"]


def _get_gspread_client() -> gspread.Client | None:
    raw_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    file_path = os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE", "").strip()

    if raw_json:
        info = json.loads(raw_json)
        creds = Credentials.from_service_account_info(info, scopes=SCOPES)
        return gspread.authorize(creds)

    if file_path and os.path.exists(file_path):
        creds = Credentials.from_service_account_file(file_path, scopes=SCOPES)
        return gspread.authorize(creds)

    return None


def build_log_row(
    crawled: bool,
    sent: bool,
    body: str,
    note: str = "",
) -> list[str]:
    timestamp = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")
    crawl_status = "Y" if crawled else "N"
    send_status = "Y" if sent else (f"N ({note})" if note else "N")
    return [timestamp, crawl_status, send_status, body]


def append_raw_log(
    crawled: bool,
    sent: bool,
    body: str,
    note: str = "",
) -> list[str]:
    sheet_url = os.environ.get("GOOGLE_SHEET_URL", "").strip()
    tab_name = os.environ.get("GOOGLE_SHEET_TAB", "raw").strip() or "raw"
    row = build_log_row(crawled=crawled, sent=sent, body=body, note=note)

    if not sheet_url:
        print("[SHEETS-SKIP] GOOGLE_SHEET_URL이 설정되지 않아 시트 적재를 건너뜁니다.")
        return row

    client = _get_gspread_client()
    if client is None:
        print(
            "[SHEETS-SKIP] 구글 서비스 계정 인증 정보가 없어 시트 적재를 건너뜁니다. "
            "(Google Sheets API 활성화 및 service_account.json 설정 후 자동 기록됨)"
        )
        return row

    try:
        spreadsheet = client.open_by_url(sheet_url)
        try:
            worksheet = spreadsheet.worksheet(tab_name)
        except gspread.WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(title=tab_name, rows=1000, cols=4)

        first_row = worksheet.row_values(1)
        if not first_row:
            worksheet.append_row(HEADERS, value_input_option="USER_ENTERED")

        worksheet.append_row(row, value_input_option="USER_ENTERED")
        print(f"[SHEETS-OK] '{tab_name}' 탭에 로그 적재 완료 ({row[0]})")
    except Exception as exc:
        print(f"[SHEETS-WARN] 구글 시트 적재 중 오류 발생 (슬랙 발송에는 영향 없음): {exc}")

    return row
```

### `src/main.py`

```python
from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv
from src.crawler import crawl_clipping
from src.sheets_logger import append_raw_log, build_log_row
from src.slack_sender import build_slack_payload, send_clipping_to_slack


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="아이보스 마케팅 뉴스클리핑 크롤러 + 슬랙 웹훅 발송 + 구글 시트 로깅"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="슬랙 전송 및 구글 시트 적재를 생략하고 결과만 출력",
    )
    parser.add_argument(
        "--latest",
        action="store_true",
        help="오늘 날짜 필터 없이 최신 게시물 1건을 강제로 수집 (테스트용)",
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="특정 날짜 지정 테스트 (형식: YYYY-MM-DD)",
    )
    return parser.parse_args()


def run() -> int:
    load_dotenv()
    args = parse_args()

    list_url = os.environ.get(
        "IBOSS_LIST_URL", "https://digitalmarketingnews.co.kr/clipping/"
    )

    try:
        post = crawl_clipping(
            list_url=list_url,
            date_str=args.date,
            use_latest=args.latest,
        )
    except Exception as exc:
        print(f"[ERROR] 크롤링 실패: {exc}")
        if not args.dry_run:
            append_raw_log(crawled=False, sent=False, body="", note=f"크롤링 에러: {exc}")
        return 1

    if not post:
        print("[SKIP] 조건에 맞는 아이보스 뉴스클리핑 게시물이 없습니다.")
        if not args.dry_run:
            append_raw_log(crawled=False, sent=False, body="", note="게시물 없음")
        return 0

    print(f"[FOUND] {post.title}")
    print(f"[URL]   {post.url}")

    if args.dry_run:
        payload = build_slack_payload(post)
        preview_row = build_log_row(crawled=True, sent=False, body=post.body, note="dry-run")
        print("\n--- [DRY-RUN] Slack Block Kit 전달 예정 페이로드 ---")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        print("\n--- [DRY-RUN] 구글 시트 'raw' 탭 적재 예정 행 ---")
        print(json.dumps(preview_row, ensure_ascii=False, indent=2))
        return 0

    sent_ok = False
    send_note = ""
    try:
        send_clipping_to_slack(post)
        sent_ok = True
        print("[SENT] 슬랙 웹훅 발송 완료")
    except Exception as exc:
        send_note = f"전송 에러: {exc}"
        print(f"[ERROR] 슬랙 웹훅 발송 실패: {exc}")

    append_raw_log(crawled=True, sent=sent_ok, body=post.body, note=send_note)
    return 0 if sent_ok else 1


if __name__ == "__main__":
    sys.exit(run())
```

### `.github/workflows/iboss_clipping.yml`

```yaml
name: iBoss News Clipping to Slack & Google Sheets

on:
  schedule:
    # 평일(월~금) KST 09:30 (UTC 00:30)
    - cron: "30 0 * * 1-5"
  workflow_dispatch:
    inputs:
      dry_run:
        description: "실제 전송/시트 적재 없이 크롤링 결과만 로그 확인"
        required: false
        default: false
        type: boolean
      use_latest:
        description: "날짜 무관 최신 글 테스트"
        required: false
        default: false
        type: boolean

jobs:
  crawl-and-send:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Run crawler, notify via Slack Webhook, and log to Google Sheets
        env:
          IBOSS_LIST_URL: https://digitalmarketingnews.co.kr/clipping/
          SLACK_WEBHOOK_URL: ${{ secrets.SLACK_WEBHOOK_URL }}
          GOOGLE_SHEET_URL: https://docs.google.com/spreadsheets/d/1M_Zgiwyom8royM13xig2GilgvQOfz8g8RwttHva8Ono/edit?gid=0#gid=0
          GOOGLE_SHEET_TAB: raw
          GOOGLE_SERVICE_ACCOUNT_JSON: ${{ secrets.GOOGLE_SERVICE_ACCOUNT_JSON }}
        run: |
          FLAGS=""
          if [ "${{ inputs.dry_run }}" = "true" ]; then FLAGS="$FLAGS --dry-run"; fi
          if [ "${{ inputs.use_latest }}" = "true" ]; then FLAGS="$FLAGS --latest"; fi
          python -m src.main $FLAGS
```

---

## 5. 최종 연동 체크리스트

1. **로컬 `.env` 생성:** `.env.example`을 `.env`로 복사하고 `SLACK_WEBHOOK_URL`에 발급받은 웹훅 URL 입력
2. **크롤러 & 슬랙 발송 검증:**
   * `python -m src.main --latest --dry-run` (파싱 확인)
   * `python -m src.main --latest` (슬랙 채널 실제 도착 확인)
3. **구글 시트 API 활성화 (안티그래비티와 함께 진행):**
   * Google Cloud Console → **Google Sheets API** 활성화 → **서비스 계정** 생성 → 키(JSON) 다운로드 후 프로젝트 루트에 `service_account.json`으로 저장
   * 대상 구글 스프레드시트(`1M_Zgiwyom8royM13xig2GilgvQOfz8g8RwttHva8Ono`) 우측 상단 **공유** → 서비스 계정 이메일을 **편집자(Editor)**로 초대
   * `python -m src.main --latest` 재실행 후 `raw` 탭에 `일시 / 크롤링 여부 / 전송 여부 / 본문` 행이 정상 적재되는지 확인
4. **GitHub Actions 배포:**
   * GitHub 저장소 **Settings → Secrets and variables → Actions**에 `SLACK_WEBHOOK_URL`, `GOOGLE_SERVICE_ACCOUNT_JSON`(JSON 파일 전체 내용) 등록
   * **Actions** 탭에서 `workflow_dispatch`로 최종 실행 검증