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
