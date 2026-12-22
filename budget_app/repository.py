"""JSONL 파일 기반 영속 저장소 계층 (3파일 분리, 스트리밍 읽기, 원자적 교체)."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Callable, Iterable, Iterator, TextIO

from .models import BudgetAppError, DEFAULT_CATEGORIES, Transaction, validate_amount, validate_month

_TX_ID_RE = re.compile(r"^TX-(\d+)$")


def replace_atomic(target: Path, writer: Callable[[TextIO], None]) -> None:
    """같은 디렉토리의 임시 파일에 기록하고 os.replace로 원자적으로 교체한다."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            writer(fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


class TransactionRepository:
    """거래 내역 JSONL 저장소 (transactions.jsonl)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def ensure_initialized(self) -> bool:
        """저장 파일이 없으면 빈 파일을 생성한다. 새로 생성했으면 True."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("", encoding="utf-8")
            return True
        return False

    def iter_transactions(self) -> Iterator[Transaction]:
        """파일을 한 줄씩 읽어 Transaction 객체로 지연 생성한다."""
        if not self.path.exists():
            return
        with self.path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    raw = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    raise BudgetAppError(
                        f"거래 파일 {line_no}행의 JSON 형식이 손상되었습니다.",
                        f"{self.path} 파일을 확인하거나 백업에서 복구하세요.",
                    ) from exc
                if not isinstance(raw, dict):
                    raise BudgetAppError(
                        f"거래 파일 {line_no}행이 객체 형식이 아닙니다.",
                        f"{self.path} 파일의 레코드 구조를 확인하세요.",
                    )
                yield Transaction.from_dict(raw)

    def next_id(self) -> str:
        """기존 거래를 스트리밍 스캔해 다음 순번 ID(TX-NNNNNN)를 생성한다."""
        max_num = 0
        for tx in self.iter_transactions():
            match = _TX_ID_RE.match(tx.id)
            if match:
                num = int(match.group(1))
                if num > max_num:
                    max_num = num
        return f"TX-{max_num + 1:06d}"

    def append(self, tx: Transaction) -> None:
        """단일 거래 레코드를 파일 끝에 추가한다."""
        self.ensure_initialized()
        line = json.dumps(tx.to_dict(), ensure_ascii=False) + "\n"
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())

    def rewrite_all(self, transactions: Iterable[Transaction]) -> None:
        """임시 파일 작성 후 원자적 교체로 전체 거래 파일을 다시 쓴다."""

        def _write(fh: TextIO) -> None:
            for tx in transactions:
                fh.write(json.dumps(tx.to_dict(), ensure_ascii=False) + "\n")

        replace_atomic(self.path, _write)


class CategoryStore:
    """카테고리 목록 JSONL 저장소 (categories.jsonl)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def ensure_initialized(self) -> bool:
        """파일이 없거나 비어 있으면 기본 카테고리를 자동 생성한다 (안 A)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists() or self.path.stat().st_size == 0:
            self.save_all(DEFAULT_CATEGORIES)
            return True
        return False

    def list_all(self) -> list[str]:
        """등록된 모든 카테고리 목록을 정렬 없이 저장 순서대로 반환한다."""
        self.ensure_initialized()
        categories: list[str] = []
        with self.path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    raw = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    raise BudgetAppError(
                        f"카테고리 파일 {line_no}행이 손상되었습니다.",
                        f"{self.path} 파일을 확인하거나 백업에서 복구하세요.",
                    ) from exc
                name = str(raw.get("name", "")).strip() if isinstance(raw, dict) else ""
                if name and name not in categories:
                    categories.append(name)
        return categories

    def exists(self, name: str) -> bool:
        return name in self.list_all()

    def save_all(self, names: Iterable[str]) -> None:
        def _write(fh: TextIO) -> None:
            for name in names:
                fh.write(json.dumps({"name": name}, ensure_ascii=False) + "\n")

        replace_atomic(self.path, _write)

    def add(self, name: str) -> None:
        categories = self.list_all()
        if name in categories:
            raise BudgetAppError(
                f"이미 존재하는 카테고리입니다: {name}",
                "category list 명령으로 현재 목록을 확인하세요.",
            )
        categories.append(name)
        self.save_all(categories)

    def remove(self, name: str) -> None:
        categories = self.list_all()
        if name not in categories:
            raise BudgetAppError(
                f"존재하지 않는 카테고리입니다: {name}",
                "category list 명령으로 등록된 카테고리를 확인하세요.",
            )
        remaining = [c for c in categories if c != name]
        self.save_all(remaining)


class BudgetStore:
    """월별 예산 JSONL 저장소 (budgets.jsonl)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def ensure_initialized(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("", encoding="utf-8")
            return True
        return False

    def load_all(self) -> dict[str, int]:
        self.ensure_initialized()
        budgets: dict[str, int] = {}
        with self.path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    raw = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    raise BudgetAppError(
                        f"예산 파일 {line_no}행이 손상되었습니다.",
                        f"{self.path} 파일을 확인하거나 백업에서 복구하세요.",
                    ) from exc
                if not isinstance(raw, dict):
                    raise BudgetAppError(
                        f"예산 파일 {line_no}행이 객체 형식이 아닙니다.",
                        f"{self.path} 파일의 레코드 구조를 확인하세요.",
                    )
                month = validate_month(str(raw.get("month", "")))
                amount = validate_amount(raw.get("amount", 0))
                budgets[month] = amount
        return budgets

    def get(self, month: str) -> int | None:
        return self.load_all().get(month)

    def set(self, month: str, amount: int) -> None:
        budgets = self.load_all()
        budgets[month] = amount

        def _write(fh: TextIO) -> None:
            for key in sorted(budgets):
                fh.write(json.dumps({"month": key, "amount": budgets[key]}, ensure_ascii=False) + "\n")

        replace_atomic(self.path, _write)


def create_backup(data_dir: Path, files: Iterable[Path]) -> Path:
    """현재 저장 파일들을 타임스탬프가 포함된 백업 폴더에 복사한다."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = data_dir / "backups" / stamp
    suffix = 1
    while backup_dir.exists():
        suffix += 1
        backup_dir = data_dir / "backups" / f"{stamp}-{suffix}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for src in files:
        if src.exists():
            shutil.copy2(src, backup_dir / src.name)
    return backup_dir
