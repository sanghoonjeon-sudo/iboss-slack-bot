from __future__ import annotations

import csv
import io
import json
import os
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import gspread
import requests
from google.oauth2.service_account import Credentials

from src.etl import MAX_ITEM_COLUMNS, normalize_body_for_etl, split_clipping_items

KST = timezone(timedelta(hours=9))
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
SHEET_ID_PATTERN = re.compile(r"/spreadsheets/d/([a-zA-Z0-9-_]+)")
HEADERS = [
    "일시",
    "크롤링 여부",
    "전송 여부",
    "본문",
    "제목",
    "원문 URL",
    "수집 방식",
    *[f"항목 {idx}" for idx in range(1, MAX_ITEM_COLUMNS + 1)],
]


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
    title: str = "",
    url: str = "",
    fetch_method: str = "",
) -> list[str]:
    timestamp = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")
    crawl_status = "Y" if crawled else "N"
    send_status = "Y" if sent else (f"N ({note})" if note else "N")
    cleaned_body = normalize_body_for_etl(body)
    items = split_clipping_items(cleaned_body)
    return [
        timestamp,
        crawl_status,
        send_status,
        cleaned_body,
        title,
        url,
        fetch_method,
        *items,
    ]


def _append_via_apps_script(apps_script_url: str, tab_name: str, row: list[str]) -> None:
    res = requests.post(
        apps_script_url,
        json={"tab": tab_name, "row": row, "headers": HEADERS},
        timeout=15,
    )
    res.raise_for_status()
    print(f"[SHEETS-OK] Apps Script를 통해 '{tab_name}' 탭에 로그 적재 완료 ({row[0]})")


def _find_sent_timestamp_in_rows(
    rows: list[list[str]],
    url: str,
    title: str = "",
) -> str | None:
    """시트 행 목록에서 동일 URL(또는 제목)의 발송 성공('전송 여부' == 'Y') 이력을 찾아 일시를 반환합니다."""
    if not rows:
        return None

    target_url = url.strip().rstrip("/")
    target_title = title.strip()
    if not target_url and not target_title:
        return None

    first_row = [cell.strip() for cell in rows[0]]
    has_header = "전송 여부" in first_row or (first_row and first_row[0] == "일시")
    if has_header:
        ts_idx = first_row.index("일시") if "일시" in first_row else 0
        sent_idx = first_row.index("전송 여부") if "전송 여부" in first_row else 2
        title_idx = first_row.index("제목") if "제목" in first_row else 4
        url_idx = first_row.index("원문 URL") if "원문 URL" in first_row else 5
        data_rows = rows[1:]
    else:
        ts_idx, sent_idx, title_idx, url_idx = 0, 2, 4, 5
        data_rows = rows

    for row in reversed(data_rows):
        sent_val = row[sent_idx].strip().upper() if len(row) > sent_idx else ""
        if sent_val != "Y":
            continue

        row_url = row[url_idx].strip().rstrip("/") if len(row) > url_idx else ""
        row_title = row[title_idx].strip() if len(row) > title_idx else ""
        sent_at = row[ts_idx].strip() if len(row) > ts_idx else "이전 실행"

        if target_url and row_url and row_url == target_url:
            return sent_at or "이전 실행"
        if target_title and row_title and row_title == target_title:
            return sent_at or "이전 실행"

    return None


def find_previous_sent_log(url: str, title: str = "") -> str | None:
    """구글 시트 'raw' 탭을 조회하여 이미 슬랙 발송이 완료된 게시물인지 확인합니다."""
    sheet_url = os.environ.get("GOOGLE_SHEET_URL", "").strip()
    tab_name = os.environ.get("GOOGLE_SHEET_TAB", "raw").strip() or "raw"
    if not sheet_url:
        return None

    match = SHEET_ID_PATTERN.search(sheet_url)
    if match:
        sheet_id = match.group(1)
        csv_url = (
            f"https://docs.google.com/spreadsheets/d/{sheet_id}"
            f"/gviz/tq?tqx=out:csv&sheet={quote(tab_name)}"
        )
        try:
            res = requests.get(
                csv_url,
                headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
                timeout=15,
                allow_redirects=False,
            )
            content_type = res.headers.get("Content-Type", "").lower()
            if res.status_code == 200 and "text/csv" in content_type:
                rows = list(csv.reader(io.StringIO(res.text)))
                return _find_sent_timestamp_in_rows(rows, url=url, title=title)
        except Exception as exc:
            print(f"[DEDUP-WARN] 시트 CSV 기반 기발송 이력 조회 실패: {exc}")

    client = _get_gspread_client()
    if client is not None:
        try:
            spreadsheet = client.open_by_url(sheet_url)
            worksheet = spreadsheet.worksheet(tab_name)
            rows = worksheet.get_all_values()
            return _find_sent_timestamp_in_rows(rows, url=url, title=title)
        except Exception as exc:
            print(f"[DEDUP-WARN] gspread 기반 기발송 이력 조회 실패: {exc}")

    return None


def append_raw_log(
    crawled: bool,
    sent: bool,
    body: str,
    note: str = "",
    title: str = "",
    url: str = "",
    fetch_method: str = "",
) -> list[str]:
    apps_script_url = os.environ.get("GOOGLE_APPS_SCRIPT_URL", "").strip()
    sheet_url = os.environ.get("GOOGLE_SHEET_URL", "").strip()
    tab_name = os.environ.get("GOOGLE_SHEET_TAB", "raw").strip() or "raw"
    row = build_log_row(
        crawled=crawled,
        sent=sent,
        body=body,
        note=note,
        title=title,
        url=url,
        fetch_method=fetch_method,
    )

    if apps_script_url:
        try:
            _append_via_apps_script(apps_script_url, tab_name, row)
        except Exception as exc:
            print(f"[SHEETS-WARN] Apps Script 시트 적재 중 오류 발생 (슬랙 발송에는 영향 없음): {exc}")
        return row

    if not sheet_url:
        print("[SHEETS-SKIP] GOOGLE_SHEET_URL이 설정되지 않아 시트 적재를 건너뜁니다.")
        return row

    client = _get_gspread_client()
    if client is None:
        print(
            "[SHEETS-SKIP] 구글 시트 연동 설정(GOOGLE_APPS_SCRIPT_URL 또는 서비스 계정)이 없어 시트 적재를 건너뜁니다."
        )
        return row

    try:
        spreadsheet = client.open_by_url(sheet_url)
        try:
            worksheet = spreadsheet.worksheet(tab_name)
        except gspread.WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(
                title=tab_name, rows=1000, cols=len(HEADERS)
            )

        first_row = worksheet.row_values(1)
        if not first_row:
            worksheet.append_row(HEADERS, value_input_option="USER_ENTERED")

        worksheet.append_row(row, value_input_option="USER_ENTERED")
        print(f"[SHEETS-OK] '{tab_name}' 탭에 로그 적재 완료 ({row[0]})")
    except Exception as exc:
        print(f"[SHEETS-WARN] 구글 시트 적재 중 오류 발생 (슬랙 발송에는 영향 없음): {exc}")

    return row
