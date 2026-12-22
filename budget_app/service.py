"""도메인 규칙, 검증, 스트리밍 검색/요약, CSV 입출력 서비스 계층."""

from __future__ import annotations

from collections import defaultdict
import csv
import heapq
from pathlib import Path
from typing import Iterator, Sequence

from .decorators import measure_time
from .models import (
    BudgetAppError,
    CSV_COLUMNS,
    ImportResult,
    SummaryReport,
    Transaction,
    TxType,
    parse_tags,
    validate_amount,
    validate_category_name,
    validate_date,
    validate_month,
    validate_tx_type,
)
from .repository import BudgetStore, CategoryStore, TransactionRepository, create_backup


class BudgetService:
    """거래·카테고리·예산 비즈니스 규칙을 담당하는 서비스 계층."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.transactions = TransactionRepository(data_dir / "transactions.jsonl")
        self.categories = CategoryStore(data_dir / "categories.jsonl")
        self.budgets = BudgetStore(data_dir / "budgets.jsonl")

    def initialize(self) -> list[str]:
        """저장소 파일 3종을 준비하고 새로 생성된 파일명을 반환한다."""
        created: list[str] = []
        if self.transactions.ensure_initialized():
            created.append(self.transactions.path.name)
        if self.categories.ensure_initialized():
            created.append(self.categories.path.name)
        if self.budgets.ensure_initialized():
            created.append(self.budgets.path.name)
        return created

    def ensure_category_exists(self, raw_category: str) -> str:
        name = validate_category_name(raw_category)
        if not self.categories.exists(name):
            available = ", ".join(self.categories.list_all())
            raise BudgetAppError(
                f"등록되지 않은 카테고리입니다: {name}",
                f"먼저 'category add'로 등록하거나 기존 카테고리({available})를 사용하세요.",
            )
        return name

    @measure_time
    def add_transaction(
        self,
        *,
        tx_date: str,
        tx_type: str,
        category: str,
        amount: str | int,
        memo: str = "",
        tags: str | Sequence[str] = "",
    ) -> Transaction:
        self.initialize()
        valid_date = validate_date(tx_date)
        valid_type: TxType = validate_tx_type(tx_type)
        valid_category = self.ensure_category_exists(category)
        valid_amount = validate_amount(amount)
        valid_tags = parse_tags(tags) if isinstance(tags, str) else tuple(t.strip() for t in tags if t.strip())
        tx = Transaction(
            id=self.transactions.next_id(),
            type=valid_type,
            date=valid_date,
            amount=valid_amount,
            category=valid_category,
            memo=memo.strip(),
            tags=valid_tags,
        )
        self.transactions.append(tx)
        return tx

    def iter_filtered(
        self,
        *,
        month: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        category: str | None = None,
        tx_type: str | None = None,
        query: str | None = None,
        tag: str | None = None,
    ) -> Iterator[Transaction]:
        """저장 파일을 한 줄씩 스트리밍하며 조건에 맞는 거래를 지연 생성한다."""
        self.initialize()
        valid_month = validate_month(month) if month else None
        valid_from = validate_date(date_from) if date_from else None
        valid_to = validate_date(date_to) if date_to else None
        if valid_from and valid_to and valid_from > valid_to:
            raise BudgetAppError(
                f"시작일({valid_from})이 종료일({valid_to})보다 늦습니다.",
                "--from 날짜를 --to 날짜 이전으로 지정하세요.",
            )
        valid_type = validate_tx_type(tx_type) if tx_type else None
        norm_category = category.strip() if category else None
        norm_query = query.strip().lower() if query else None
        norm_tag = tag.strip().lower() if tag else None

        for tx in self.transactions.iter_transactions():
            if valid_month and not tx.date.startswith(valid_month + "-"):
                continue
            if valid_from and tx.date < valid_from:
                continue
            if valid_to and tx.date > valid_to:
                continue
            if norm_category and tx.category != norm_category:
                continue
            if valid_type and tx.type != valid_type:
                continue
            if norm_query and norm_query not in tx.memo.lower():
                continue
            if norm_tag and not any(t.lower() == norm_tag for t in tx.tags):
                continue
            yield tx

    @measure_time
    def list_latest(self, limit: int = 20) -> list[Transaction]:
        """스트리밍 제너레이터에서 최신순 상위 limit건만 메모리에 유지한다."""
        if limit <= 0:
            raise BudgetAppError(
                f"--limit 값은 1 이상이어야 합니다: {limit}",
                "예: list --limit 10",
            )
        self.initialize()
        return heapq.nlargest(
            limit,
            self.transactions.iter_transactions(),
            key=lambda tx: (tx.date, tx.id),
        )

    @measure_time
    def search(
        self,
        *,
        date_from: str | None = None,
        date_to: str | None = None,
        category: str | None = None,
        tx_type: str | None = None,
        query: str | None = None,
        tag: str | None = None,
        limit: int | None = None,
    ) -> list[Transaction]:
        """제너레이터 필터 파이프라인으로 검색한 결과를 최신순으로 반환한다."""
        stream = self.iter_filtered(
            date_from=date_from,
            date_to=date_to,
            category=category,
            tx_type=tx_type,
            query=query,
            tag=tag,
        )
        if limit is not None:
            if limit <= 0:
                raise BudgetAppError(
                    f"--limit 값은 1 이상이어야 합니다: {limit}",
                    "예: search --category food --limit 10",
                )
            return heapq.nlargest(limit, stream, key=lambda tx: (tx.date, tx.id))
        return sorted(stream, key=lambda tx: (tx.date, tx.id), reverse=True)

    @measure_time
    def update_transaction(
        self,
        tx_id: str,
        *,
        tx_date: str | None = None,
        tx_type: str | None = None,
        category: str | None = None,
        amount: str | int | None = None,
        memo: str | None = None,
        tags: str | None = None,
    ) -> Transaction:
        """지정한 ID의 거래 필드를 수정하고 파일을 원자적으로 교체한다 (옵션 기반 안 A)."""
        self.initialize()
        target_id = tx_id.strip()
        if all(v is None for v in (tx_date, tx_type, category, amount, memo, tags)):
            raise BudgetAppError(
                "수정할 필드가 지정되지 않았습니다.",
                "예: update --id TX-000001 --amount 12000 --memo 수정됨",
            )

        updated_tx: Transaction | None = None
        new_rows: list[Transaction] = []
        for tx in self.transactions.iter_transactions():
            if tx.id == target_id:
                valid_date = validate_date(tx_date) if tx_date is not None else tx.date
                valid_type = validate_tx_type(tx_type) if tx_type is not None else tx.type
                valid_category = self.ensure_category_exists(category) if category is not None else tx.category
                valid_amount = validate_amount(amount) if amount is not None else tx.amount
                valid_memo = memo.strip() if memo is not None else tx.memo
                valid_tags = parse_tags(tags) if tags is not None else tx.tags
                updated_tx = Transaction(
                    id=tx.id,
                    type=valid_type,
                    date=valid_date,
                    amount=valid_amount,
                    category=valid_category,
                    memo=valid_memo,
                    tags=valid_tags,
                )
                new_rows.append(updated_tx)
            else:
                new_rows.append(tx)

        if updated_tx is None:
            raise BudgetAppError(
                f"없는 데이터입니다: id={target_id}",
                "list 명령으로 존재하는 거래 ID를 확인하세요.",
            )
        self.transactions.rewrite_all(new_rows)
        return updated_tx

    @measure_time
    def delete_transaction(self, tx_id: str) -> Transaction:
        """지정한 ID의 거래를 삭제하고 파일을 원자적으로 교체한다."""
        self.initialize()
        target_id = tx_id.strip()
        deleted: Transaction | None = None
        remaining: list[Transaction] = []
        for tx in self.transactions.iter_transactions():
            if tx.id == target_id and deleted is None:
                deleted = tx
            else:
                remaining.append(tx)

        if deleted is None:
            raise BudgetAppError(
                f"없는 데이터입니다: id={target_id}",
                "list 명령으로 존재하는 거래 ID를 확인하세요.",
            )
        self.transactions.rewrite_all(remaining)
        return deleted

    @measure_time
    def summary(self, month: str, top: int = 5) -> SummaryReport:
        """특정 월의 거래를 스트리밍 집계해 요약 리포트를 생성한다."""
        self.initialize()
        valid_month = validate_month(month)
        if top <= 0:
            raise BudgetAppError(
                f"--top 값은 1 이상이어야 합니다: {top}",
                "예: summary --month 2024-01 --top 3",
            )
        total_income = 0
        total_expense = 0
        count = 0
        expense_by_cat: dict[str, int] = defaultdict(int)

        for tx in self.iter_filtered(month=valid_month):
            count += 1
            if tx.type == "income":
                total_income += tx.amount
            else:
                total_expense += tx.amount
                expense_by_cat[tx.category] += tx.amount

        top_expenses = sorted(
            expense_by_cat.items(),
            key=lambda item: (-item[1], item[0]),
        )[:top]

        budget_amount = self.budgets.get(valid_month)
        usage_pct: float | None = None
        exceeded = False
        if budget_amount is not None:
            usage_pct = (total_expense / budget_amount) * 100.0
            exceeded = total_expense > budget_amount

        return SummaryReport(
            month=valid_month,
            count=count,
            total_income=total_income,
            total_expense=total_expense,
            balance=total_income - total_expense,
            top_expenses=top_expenses,
            budget_amount=budget_amount,
            budget_usage_pct=usage_pct,
            budget_exceeded=exceeded,
        )

    def set_budget(self, month: str, amount: str | int) -> tuple[str, int]:
        self.initialize()
        valid_month = validate_month(month)
        valid_amount = validate_amount(amount)
        self.budgets.set(valid_month, valid_amount)
        return valid_month, valid_amount

    def get_budget(self, month: str) -> int | None:
        self.initialize()
        return self.budgets.get(validate_month(month))

    def list_budgets(self) -> dict[str, int]:
        self.initialize()
        return self.budgets.load_all()

    def list_categories(self) -> list[str]:
        self.initialize()
        return self.categories.list_all()

    def add_category(self, name: str) -> str:
        self.initialize()
        valid_name = validate_category_name(name)
        self.categories.add(valid_name)
        return valid_name

    def remove_category(self, name: str) -> str:
        """사용 중인 거래가 있으면 삭제를 차단한다."""
        self.initialize()
        valid_name = validate_category_name(name)
        in_use_count = sum(1 for tx in self.transactions.iter_transactions() if tx.category == valid_name)
        if in_use_count > 0:
            raise BudgetAppError(
                f"카테고리 '{valid_name}'을(를) 사용하는 거래가 {in_use_count}건 있어 삭제할 수 없습니다.",
                "먼저 해당 거래의 카테고리를 'update'로 변경하거나 삭제한 뒤 다시 시도하세요.",
            )
        self.categories.remove(valid_name)
        return valid_name

    @measure_time
    def export_csv(
        self,
        out_path: Path,
        *,
        month: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> int:
        """조건에 맞는 거래를 스트리밍으로 UTF-8 CSV 파일에 내보낸다."""
        if not month and not date_from and not date_to:
            raise BudgetAppError(
                "export 조건이 필요합니다 (--month 또는 --from/--to).",
                "예: export --out export.csv --month 2024-01",
            )
        if month and (date_from or date_to):
            raise BudgetAppError(
                "--month와 --from/--to는 함께 사용할 수 없습니다.",
                "둘 중 하나만 지정하세요.",
            )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with out_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            for tx in self.iter_filtered(month=month, date_from=date_from, date_to=date_to):
                writer.writerow(
                    {
                        "date": tx.date,
                        "type": tx.type,
                        "category": tx.category,
                        "amount": tx.amount,
                        "memo": tx.memo,
                        "tags": ",".join(tx.tags),
                    }
                )
                count += 1
        return count

    @measure_time
    def import_csv(self, src_path: Path) -> ImportResult:
        """UTF-8 CSV 파일에서 거래를 일괄 검증·등록한다."""
        self.initialize()
        if not src_path.exists():
            raise BudgetAppError(
                f"가져올 CSV 파일을 찾을 수 없습니다: {src_path}",
                "파일 경로를 확인하세요.",
            )
        imported = 0
        skipped = 0
        errors: list[str] = []
        required = {"date", "type", "category", "amount"}

        with src_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            headers = set(reader.fieldnames or [])
            missing = sorted(required - headers)
            if missing:
                raise BudgetAppError(
                    f"CSV 필수 헤더가 누락되었습니다: {', '.join(missing)}",
                    f"필수 컬럼: {', '.join(CSV_COLUMNS)} (UTF-8, 헤더 포함)",
                )
            for row_no, row in enumerate(reader, start=2):
                try:
                    self.add_transaction(
                        tx_date=row.get("date") or "",
                        tx_type=row.get("type") or "",
                        category=row.get("category") or "",
                        amount=row.get("amount") or "",
                        memo=row.get("memo") or "",
                        tags=row.get("tags") or "",
                    )
                    imported += 1
                except BudgetAppError as exc:
                    skipped += 1
                    errors.append(f"{row_no}행 건너뜀: {exc.reason}")

        return ImportResult(imported=imported, skipped=skipped, errors=errors)

    def backup(self) -> Path:
        """저장 파일 3종을 타임스탬프 백업 폴더로 복사한다 (보너스 과제)."""
        self.initialize()
        return create_backup(
            self.data_dir,
            (self.transactions.path, self.categories.path, self.budgets.path),
        )
