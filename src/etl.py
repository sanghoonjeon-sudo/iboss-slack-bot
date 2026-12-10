from __future__ import annotations

import re

MAX_ITEM_COLUMNS = 10
TRUNCATION_MARKER = "...(중략, 아래 원문 링크에서 전체 확인)"


def normalize_body_for_etl(body: str) -> str:
    """ETL 적재 전 본문에서 중략 안내 문구와 불필요한 공백을 정리합니다."""
    if not body:
        return ""
    cleaned = body.replace(TRUNCATION_MARKER, "").strip()
    lines = [line.strip() for line in cleaned.splitlines()]
    return "\n".join(lines).strip()


def split_clipping_items(body: str, max_items: int = MAX_ITEM_COLUMNS) -> list[str]:
    """번호(`1.`, `2.`, ...) 기준으로 뉴스클리핑 본문을 항목별 배열로 분리합니다."""
    normalized = normalize_body_for_etl(body)
    if not normalized:
        return [""] * max_items

    items: list[str] = []
    current_lines: list[str] = []

    for line in normalized.splitlines():
        if re.match(r"^\d+\.\s+", line):
            if current_lines:
                items.append("\n".join(current_lines).strip())
            current_lines = [line]
        elif line:
            current_lines.append(line)

    if current_lines:
        items.append("\n".join(current_lines).strip())

    if len(items) > max_items:
        head = items[: max_items - 1]
        tail = "\n\n".join(items[max_items - 1 :])
        items = [*head, tail]

    while len(items) < max_items:
        items.append("")

    return items
