"""외부 라이브러리 없이 한글 폭을 고려해 콘솔 출력을 정렬하는 포맷터."""

from __future__ import annotations

from typing import Sequence
import unicodedata

from .models import SummaryReport, Transaction


def display_width(text: str) -> int:
    """터미널 출력 기준 문자열 폭을 계산한다 (한글 등 전각 문자=2)."""
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def pad_right(text: str, width: int) -> str:
    """문자열 오른쪽에 공백을 채워 목표 표시 폭을 맞춘다."""
    gap = width - display_width(text)
    return text + (" " * gap if gap > 0 else "")


def pad_left(text: str, width: int) -> str:
    """문자열 왼쪽에 공백을 채워 목표 표시 폭을 맞춘다."""
    gap = width - display_width(text)
    return (" " * gap if gap > 0 else "") + text


def format_transactions(rows: Sequence[Transaction]) -> str:
    """거래 목록을 정렬된 텍스트 표로 반환한다."""
    if not rows:
        return "표시할 거래 내역이 없습니다."

    id_w = max(display_width(r.id) for r in rows)
    cat_w = max(display_width(r.category) for r in rows)
    amt_w = max(display_width(f"{r.amount:,}") for r in rows)

    lines: list[str] = []
    for r in rows:
        parts = [
            pad_right(r.id, id_w),
            r.date,
            pad_right(r.type, 7),
            pad_right(r.category, cat_w),
            pad_left(f"{r.amount:,}", amt_w),
        ]
        if r.memo:
            parts.append(r.memo)
        if r.tags:
            parts.append("#" + " #".join(r.tags))
        lines.append(" | ".join(parts))
    return "\n".join(lines)


def format_summary(report: SummaryReport) -> str:
    """월별 요약 리포트를 사람이 읽기 쉬운 문자열로 반환한다."""
    if report.count == 0:
        lines = [f"{report.month} 데이터 없음"]
        if report.budget_amount is not None:
            lines.append(f"예산: {report.budget_amount:,}원 (사용률 0.0%)")
        return "\n".join(lines)

    lines = [
        f"[{report.month} 요약] (총 {report.count}건)",
        f"총 수입: {report.total_income:,}원",
        f"총 지출: {report.total_expense:,}원",
        f"잔액: {report.balance:,}원",
    ]
    if report.budget_amount is not None and report.budget_usage_pct is not None:
        lines.append(f"예산: {report.budget_amount:,}원 (사용률 {report.budget_usage_pct:.1f}%)")
        if report.budget_exceeded:
            over = report.total_expense - report.budget_amount
            lines.append(f"[경고] 월 예산을 {over:,}원 초과했습니다!")
    else:
        lines.append("예산: 미설정 (budget set --month " + report.month + " --amount <금액>)")

    if report.top_expenses:
        lines.append("")
        lines.append(f"지출 TOP {len(report.top_expenses)}")
        for idx, (cat, total) in enumerate(report.top_expenses, start=1):
            lines.append(f"{idx}) {cat} {total:,}원")
    else:
        lines.append("")
        lines.append("지출 내역 없음")

    return "\n".join(lines)
