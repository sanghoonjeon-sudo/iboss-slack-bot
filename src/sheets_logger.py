from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import gspread
import requests
from google.oauth2.service_account import Credentials

from src.etl import MAX_ITEM_COLUMNS, normalize_body_for_etl, split_clipping_items

KST = timezone(timedelta(hours=9))
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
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
