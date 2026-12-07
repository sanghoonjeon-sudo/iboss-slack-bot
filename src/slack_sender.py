from __future__ import annotations

import os
import re
from typing import Any
import requests

from src.crawler import ClippingPost

SLACK_SECTION_MAX_CHARS = 2900
IBOSS_KAKAO_URL = "https://www.i-boss.co.kr/ab-5545-62"


def _format_mrkdwn_body(body: str) -> str:
    formatted_lines: list[str] = []
    for line in body.splitlines():
        if re.match(r"^\d+\.\s+", line):
            formatted_lines.append(f"*{line}*")
        else:
            formatted_lines.append(line)
    return "\n".join(formatted_lines)


def _split_into_sections(title: str, formatted_body: str) -> list[dict[str, Any]]:
    chunks = formatted_body.split("\n\n")
    sections: list[dict[str, Any]] = []
    current = f"*{title}*"

    for chunk in chunks:
        candidate = f"{current}\n\n{chunk}" if current else chunk
        if len(candidate) <= SLACK_SECTION_MAX_CHARS:
            current = candidate
        else:
            if current:
                sections.append(
                    {"type": "section", "text": {"type": "mrkdwn", "text": current}}
                )
            current = chunk[:SLACK_SECTION_MAX_CHARS]

    if current:
        sections.append(
            {"type": "section", "text": {"type": "mrkdwn", "text": current}}
        )

    return sections


def build_slack_payload(post: ClippingPost) -> dict[str, Any]:
    formatted_body = _format_mrkdwn_body(post.body)
    body_sections = _split_into_sections(post.title, formatted_body)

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
            *body_sections,
            {"type": "divider"},
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"🔗 <{post.url}|아이보스 원문 보기>  ·  💬 <{IBOSS_KAKAO_URL}|매일 카톡으로 뉴스보기>",
                    }
                ],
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
