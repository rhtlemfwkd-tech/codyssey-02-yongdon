"""도메인 데이터 모델, 예외 및 검증 유틸리티."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import re
from typing import Any, Literal

TxType = Literal["income", "expense"]

VALID_TX_TYPES: tuple[TxType, ...] = ("income", "expense")
DEFAULT_CATEGORIES: tuple[str, ...] = ("food", "transport", "rent", "salary", "etc")
CSV_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount", "memo", "tags")

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CATEGORY_RE = re.compile(r"^[0-9A-Za-z가-힣_-]+$")


class BudgetAppError(Exception):
    """스택트레이스 대신 원인과 해결 힌트를 전달하는 애플리케이션 예외."""

    def __init__(self, reason: str, hint: str = "", exit_code: int = 1) -> None:
        super().__init__(reason)
        self.reason = reason
        self.hint = hint
        self.exit_code = exit_code


@dataclass(frozen=True)
class Transaction:
    """단일 수입/지출 거래 레코드."""

    id: str
    type: TxType
    date: str
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "date": self.date,
            "amount": self.amount,
            "category": self.category,
            "memo": self.memo,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Transaction:
        tx_id = str(raw.get("id", "")).strip()
        tx_type = validate_tx_type(str(raw.get("type", "")))
        tx_date = validate_date(str(raw.get("date", "")))
        amount = validate_amount(raw.get("amount", 0))
        category = str(raw.get("category", "")).strip()
        if not tx_id:
            raise BudgetAppError(
                "거래 ID가 비어 있습니다.",
                "저장 파일(transactions.jsonl)의 레코드 형식을 확인하세요.",
            )
        if not category:
            raise BudgetAppError(
                "카테고리가 비어 있습니다.",
                "저장 파일(transactions.jsonl)의 category 필드를 확인하세요.",
            )
        memo = str(raw.get("memo", "") or "")
        raw_tags = raw.get("tags", [])
        if isinstance(raw_tags, str):
            tags = parse_tags(raw_tags)
        elif isinstance(raw_tags, (list, tuple)):
            tags = tuple(str(t).strip() for t in raw_tags if str(t).strip())
        else:
            tags = ()
        return cls(
            id=tx_id,
            type=tx_type,
            date=tx_date,
            amount=amount,
            category=category,
            memo=memo,
            tags=tags,
        )


@dataclass(frozen=True)
class SummaryReport:
    """월별 요약 리포트."""

    month: str
    count: int
    total_income: int
    total_expense: int
    balance: int
    top_expenses: list[tuple[str, int]]
    budget_amount: int | None
    budget_usage_pct: float | None
    budget_exceeded: bool


@dataclass(frozen=True)
class ImportResult:
    """CSV 가져오기 처리 결과."""

    imported: int
    skipped: int
    errors: list[str]


def validate_date(value: str) -> str:
    """YYYY-MM-DD 형식 및 실제 달력 날짜 여부를 검증한다."""
    text = value.strip()
    if not _DATE_RE.match(text):
        raise BudgetAppError(
            "날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).",
            "예: 2024-01-15",
        )
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise BudgetAppError(
            f"존재하지 않는 날짜입니다: {text}",
            "월(01~12)과 일(01~31) 범위를 확인하세요. 예: 2024-01-15",
        ) from exc
    return text


def validate_month(value: str) -> str:
    """YYYY-MM 월 형식을 검증한다."""
    text = value.strip()
    if not _MONTH_RE.match(text):
        raise BudgetAppError(
            "월 형식이 올바르지 않습니다 (YYYY-MM).",
            "예: 2024-01",
        )
    return text


def validate_tx_type(value: str) -> TxType:
    """거래 타입(income/expense)을 검증한다."""
    text = value.strip().lower()
    if text not in VALID_TX_TYPES:
        raise BudgetAppError(
            f"허용되지 않은 거래 타입입니다: {value!r}",
            "income 또는 expense 중 하나를 입력하세요.",
        )
    return text  # type: ignore[return-value]


def validate_amount(value: Any) -> int:
    """양수 정수 금액을 검증한다."""
    if isinstance(value, bool):
        raise BudgetAppError(
            "금액은 양수 정수여야 합니다.",
            "예: 15000",
        )
    text = str(value).strip().replace(",", "")
    if not text:
        raise BudgetAppError(
            "금액이 비어 있습니다.",
            "0보다 큰 정수를 입력하세요. 예: 15000",
        )
    try:
        num = int(text)
    except ValueError as exc:
        raise BudgetAppError(
            f"금액이 정수가 아닙니다: {value!r}",
            "쉼표 없이 양수 정수를 입력하세요. 예: 15000",
        ) from exc
    if num <= 0:
        raise BudgetAppError(
            f"금액은 0보다 커야 합니다: {num}",
            "양수 금액을 입력하세요. 예: 15000",
        )
    return num


def validate_category_name(value: str) -> str:
    """카테고리 이름 형식을 검증한다."""
    text = value.strip()
    if not text:
        raise BudgetAppError(
            "카테고리 이름이 비어 있습니다.",
            "예: food, transport, cafe",
        )
    if not _CATEGORY_RE.match(text):
        raise BudgetAppError(
            f"카테고리 이름에 허용되지 않은 문자가 있습니다: {text!r}",
            "영문, 숫자, 한글, 밑줄(_), 하이픈(-)만 사용하세요.",
        )
    return text


def parse_tags(raw: str) -> tuple[str, ...]:
    """쉼표로 구분된 태그 문자열을 중복 없는 튜플로 정규화한다."""
    seen: list[str] = []
    for part in raw.split(","):
        tag = part.strip()
        if tag and tag not in seen:
            seen.append(tag)
    return tuple(seen)
