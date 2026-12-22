"""콘솔 CLI 계층: argparse 파싱, 대화형 입력, 출력, 종료 코드 관리."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import sys
import time
from typing import Callable, Sequence

from .decorators import handle_cli_errors
from .formatter import format_summary, format_transactions
from .models import (
    BudgetAppError,
    parse_tags,
    validate_amount,
    validate_category_name,
    validate_date,
    validate_tx_type,
)
from .service import BudgetService


class FriendlyArgumentParser(argparse.ArgumentParser):
    """argparse 기본 usage/에러를 BudgetAppError로 변환해 일관된 형식을 유지한다."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise BudgetAppError(
            f"명령어 인자가 올바르지 않습니다: {message}",
            "사용법은 --help 옵션으로 확인하세요.",
            exit_code=2,
        )


def _prompt_until_valid(
    prompt: str,
    validator: Callable[[str], str | int],
    *,
    optional: bool = False,
) -> str:
    while True:
        raw = input(prompt)
        if optional and not raw.strip():
            return ""
        try:
            validated = validator(raw)
            return str(validated)
        except BudgetAppError as exc:
            print(f"[오류] {exc.reason}", file=sys.stderr)
            if exc.hint:
                print(f"[힌트] {exc.hint}", file=sys.stderr)


def _build_parser() -> argparse.ArgumentParser:
    root_common = argparse.ArgumentParser(add_help=False)
    root_common.add_argument(
        "--data-dir",
        type=Path,
        default=Path("./data"),
        help="데이터 저장 디렉토리 (기본값: ./data)",
    )
    root_common.add_argument(
        "--verbose",
        action="store_true",
        help="실행 로그와 소요 시간을 stderr로 출력",
    )

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--data-dir",
        type=Path,
        default=argparse.SUPPRESS,
        help="데이터 저장 디렉토리 (기본값: ./data)",
    )
    common.add_argument(
        "--verbose",
        action="store_true",
        default=argparse.SUPPRESS,
        help="실행 로그와 소요 시간을 stderr로 출력",
    )

    parser = FriendlyArgumentParser(
        prog="python -m budget_app",
        description="파일 기반 콘솔 용돈 기입장 (표준 라이브러리 전용)",
        parents=[root_common],
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # add (대화형)
    sub.add_parser("add", parents=[common], help="거래 내역 추가 (대화형 입력)")

    # list
    p_list = sub.add_parser("list", parents=[common], help="최신순 거래 목록 조회 (스트리밍)")
    p_list.add_argument("--limit", type=int, default=20, help="최대 출력 건수 (기본값: 20)")

    # search
    p_search = sub.add_parser("search", parents=[common], help="조건별 거래 검색 (스트리밍)")
    p_search.add_argument("--from", dest="date_from", help="시작 날짜 (YYYY-MM-DD)")
    p_search.add_argument("--to", dest="date_to", help="종료 날짜 (YYYY-MM-DD)")
    p_search.add_argument("--category", help="카테고리 필터")
    p_search.add_argument("--type", dest="tx_type", help="거래 타입 (income/expense)")
    p_search.add_argument("--q", dest="query", help="메모 키워드")
    p_search.add_argument("--tag", help="태그 필터")
    p_search.add_argument("--limit", type=int, help="최대 출력 건수")

    # update (옵션 기반 - 안 A)
    p_update = sub.add_parser("update", parents=[common], help="거래 내역 수정 (옵션 기반)")
    p_update.add_argument("--id", dest="tx_id", required=True, help="수정할 거래 ID")
    p_update.add_argument("--date", dest="tx_date", help="새 날짜 (YYYY-MM-DD)")
    p_update.add_argument("--type", dest="tx_type", help="새 타입 (income/expense)")
    p_update.add_argument("--category", help="새 카테고리")
    p_update.add_argument("--amount", help="새 금액 (양수 정수)")
    p_update.add_argument("--memo", help="새 메모")
    p_update.add_argument("--tags", help="새 태그 (쉼표 구분)")

    # delete
    p_delete = sub.add_parser("delete", parents=[common], help="거래 내역 삭제")
    p_delete.add_argument("--id", dest="tx_id", required=True, help="삭제할 거래 ID")

    # summary
    p_summary = sub.add_parser("summary", parents=[common], help="월별 요약 및 카테고리 지출 TOP N")
    p_summary.add_argument("--month", required=True, help="조회 월 (YYYY-MM)")
    p_summary.add_argument("--top", type=int, default=5, help="카테고리 지출 TOP N (기본값: 5)")

    # budget
    p_budget = sub.add_parser("budget", parents=[common], help="월 예산 설정/조회")
    budget_sub = p_budget.add_subparsers(dest="budget_action", required=True)
    p_bset = budget_sub.add_parser("set", parents=[common], help="월 예산 설정")
    p_bset.add_argument("--month", required=True, help="대상 월 (YYYY-MM)")
    p_bset.add_argument("--amount", required=True, help="예산 금액 (양수 정수)")
    p_bget = budget_sub.add_parser("get", parents=[common], help="월 예산 조회")
    p_bget.add_argument("--month", help="조회 월 (생략 시 전체 조회)")

    # category
    p_cat = sub.add_parser("category", parents=[common], help="카테고리 관리")
    cat_sub = p_cat.add_subparsers(dest="category_action", required=True)
    p_cadd = cat_sub.add_parser("add", parents=[common], help="카테고리 추가")
    p_cadd.add_argument("--name", help="카테고리명 (생략 시 대화형 입력)")
    cat_sub.add_parser("list", parents=[common], help="카테고리 목록 조회")
    p_crm = cat_sub.add_parser("remove", parents=[common], help="카테고리 삭제 (사용 중이면 차단)")
    p_crm.add_argument("--name", help="삭제할 카테고리명 (생략 시 대화형 입력)")

    # export
    p_export = sub.add_parser("export", parents=[common], help="거래 내역 CSV 내보내기")
    p_export.add_argument("--out", dest="out_path", type=Path, required=True, help="출력 CSV 경로")
    p_export.add_argument("--month", help="대상 월 (YYYY-MM)")
    p_export.add_argument("--from", dest="date_from", help="시작 날짜 (YYYY-MM-DD)")
    p_export.add_argument("--to", dest="date_to", help="종료 날짜 (YYYY-MM-DD)")

    # import
    p_import = sub.add_parser("import", parents=[common], help="CSV 파일에서 거래 일괄 가져오기")
    p_import.add_argument("--from", dest="src_path", type=Path, required=True, help="입력 CSV 경로")

    # backup (보너스)
    sub.add_parser("backup", parents=[common], help="타임스탬프 데이터 백업 생성 (보너스)")

    return parser


def _dispatch(args: argparse.Namespace, service: BudgetService) -> int:
    created = service.initialize()
    if created and args.verbose:
        print(f"[초기화] 생성됨: {', '.join(created)}", file=sys.stderr)

    cmd = args.command

    if cmd == "add":
        tx_date = _prompt_until_valid("날짜(YYYY-MM-DD): ", validate_date)
        tx_type = _prompt_until_valid("타입(income/expense): ", validate_tx_type)
        available = ", ".join(service.list_categories())
        print(f"등록된 카테고리: {available}")
        category = _prompt_until_valid("카테고리: ", service.ensure_category_exists)
        amount = _prompt_until_valid("금액(양수): ", validate_amount)
        memo = input("메모(선택): ").strip()
        tags_raw = input("태그(쉼표로 구분, 없으면 엔터): ").strip()
        tx = service.add_transaction(
            tx_date=tx_date,
            tx_type=tx_type,
            category=category,
            amount=amount,
            memo=memo,
            tags=parse_tags(tags_raw),
        )
        print(f"[저장 완료] id={tx.id}")
        return 0

    if cmd == "list":
        rows = service.list_latest(limit=args.limit)
        print(format_transactions(rows))
        return 0

    if cmd == "search":
        rows = service.search(
            date_from=args.date_from,
            date_to=args.date_to,
            category=args.category,
            tx_type=args.tx_type,
            query=args.query,
            tag=args.tag,
            limit=args.limit,
        )
        print(format_transactions(rows))
        return 0

    if cmd == "update":
        tx = service.update_transaction(
            args.tx_id,
            tx_date=args.tx_date,
            tx_type=args.tx_type,
            category=args.category,
            amount=args.amount,
            memo=args.memo,
            tags=args.tags,
        )
        print(f"[수정 완료] id={tx.id}")
        return 0

    if cmd == "delete":
        tx = service.delete_transaction(args.tx_id)
        print(f"[삭제 완료] id={tx.id}")
        return 0

    if cmd == "summary":
        report = service.summary(month=args.month, top=args.top)
        print(format_summary(report))
        return 0

    if cmd == "budget":
        if args.budget_action == "set":
            month, amount = service.set_budget(args.month, args.amount)
            print(f"[저장 완료] {month} 예산 {amount:,}원")
            return 0
        if args.month:
            amount = service.get_budget(args.month)
            if amount is None:
                print(f"{args.month} 예산: 미설정")
            else:
                print(f"{args.month} 예산: {amount:,}원")
            return 0
        budgets = service.list_budgets()
        if not budgets:
            print("설정된 예산이 없습니다.")
            return 0
        for month, amount in budgets.items():
            print(f"- {month}: {amount:,}원")
        return 0

    if cmd == "category":
        if args.category_action == "add":
            name = args.name if args.name is not None else _prompt_until_valid("카테고리명: ", validate_category_name)
            added = service.add_category(name)
            print(f"[저장 완료] category={added}")
            return 0
        if args.category_action == "list":
            for name in service.list_categories():
                print(f"- {name}")
            return 0
        name = args.name if args.name is not None else _prompt_until_valid("삭제할 카테고리명: ", validate_category_name)
        removed = service.remove_category(name)
        print(f"[삭제 완료] category={removed}")
        return 0

    if cmd == "export":
        count = service.export_csv(
            args.out_path,
            month=args.month,
            date_from=args.date_from,
            date_to=args.date_to,
        )
        print(f"[완료] {args.out_path} ({count} records)")
        return 0

    if cmd == "import":
        result = service.import_csv(args.src_path)
        print(f"[완료] imported={result.imported}, skipped={result.skipped}")
        for msg in result.errors[:10]:
            print(f"  - {msg}", file=sys.stderr)
        if len(result.errors) > 10:
            print(f"  ... 외 {len(result.errors) - 10}건", file=sys.stderr)
        return 0

    if cmd == "backup":
        backup_dir = service.backup()
        print(f"[백업 완료] {backup_dir}")
        return 0

    raise BudgetAppError(
        f"알 수 없는 명령입니다: {cmd}",
        "사용법은 --help 옵션으로 확인하세요.",
        exit_code=2,
    )


@handle_cli_errors
def main(argv: Sequence[str] | None = None) -> int:
    """CLI 진입점. 정상 종료 0, 오류 종료 비0을 반환한다."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    service = BudgetService(args.data_dir)
    start = time.perf_counter()
    try:
        return _dispatch(args, service)
    finally:
        if args.verbose:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"[LOG {ts}] {args.command} ({elapsed_ms:.1f}ms)", file=sys.stderr)
