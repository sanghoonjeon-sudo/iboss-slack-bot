from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv
from src.crawler import crawl_clipping
from src.sheets_logger import (
    HEADERS,
    append_raw_log,
    build_log_row,
    find_previous_sent_log,
)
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
    parser.add_argument(
        "--force",
        action="store_true",
        help="기발송 이력이 있어도 중복 방지 검사를 무시하고 강제 발송",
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

    already_sent_at = None
    if not args.force:
        already_sent_at = find_previous_sent_log(url=post.url, title=post.title)

    if args.dry_run:
        dedup_msg = (
            f"기발송 이력 있음 ({already_sent_at}) -> 실제 실행 시 SKIP 처리됨"
            if already_sent_at
            else "기발송 이력 없음 (신규 발송 대상)"
        )
        print(f"[DEDUP] {dedup_msg}")
        payload = build_slack_payload(post)
        etl_body = post.full_body or post.body
        preview_row = build_log_row(
            crawled=True,
            sent=False,
            body=etl_body,
            note="dry-run",
            title=post.title,
            url=post.url,
            fetch_method=post.fetch_method,
        )
        preview_record = dict(zip(HEADERS, preview_row))
        print("\n--- [DRY-RUN] Slack Block Kit 전달 예정 페이로드 ---")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        print("\n--- [DRY-RUN] 구글 시트 'raw' 탭 적재 예정 ETL 행 ---")
        print(json.dumps(preview_record, ensure_ascii=False, indent=2))
        return 0

    if already_sent_at:
        print(
            f"[SKIP] 이미 발송 완료된 게시물입니다 (기발송 일시: {already_sent_at}). "
            "중복 발송 및 중복 시트 적재를 건너뜁니다."
        )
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

    append_raw_log(
        crawled=True,
        sent=sent_ok,
        body=post.full_body or post.body,
        note=send_note,
        title=post.title,
        url=post.url,
        fetch_method=post.fetch_method,
    )
    return 0 if sent_ok else 1


if __name__ == "__main__":
    sys.exit(run())
