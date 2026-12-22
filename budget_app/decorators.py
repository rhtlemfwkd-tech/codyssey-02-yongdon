"""공통 관심사(예외 변환, 실행 로그, 시간 측정)를 분리하는 데코레이터."""

from __future__ import annotations

from datetime import datetime
from functools import wraps
import sys
import time
from typing import Any, Callable, ParamSpec, TypeVar

from .models import BudgetAppError

P = ParamSpec("P")
R = TypeVar("R")


def handle_cli_errors(func: Callable[P, int]) -> Callable[P, int]:
    """스택트레이스 대신 원인 + 힌트를 출력하고 종료 코드를 반환한다."""

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except BudgetAppError as exc:
            print(f"[오류] {exc.reason}", file=sys.stderr)
            if exc.hint:
                print(f"[힌트] {exc.hint}", file=sys.stderr)
            return exc.exit_code
        except (KeyboardInterrupt, EOFError):
            print("\n[중단] 사용자 입력이 취소되었습니다.", file=sys.stderr)
            return 130
        except OSError as exc:
            print(f"[오류] 파일 입출력 오류: {exc.strerror or exc}", file=sys.stderr)
            print("[힌트] 파일 경로와 쓰기 권한을 확인하세요.", file=sys.stderr)
            return 1

    return wrapper


def timed_log(label: str | None = None, enabled: bool = False) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """함수 실행 시각과 소요 시간을 stderr에 기록하는 데코레이터."""

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        op_name = label or func.__name__

        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            start = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                if enabled:
                    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    print(f"[LOG {ts}] {op_name} ({elapsed_ms:.1f}ms)", file=sys.stderr)

        return wrapper

    return decorator


def measure_time(func: Callable[P, R]) -> Callable[P, R]:
    """verbose 옵션 없이도 마지막 실행 시간(ms)을 속성으로 남기는 경량 측정 데코레이터."""

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            wrapper.last_elapsed_ms = elapsed_ms  # type: ignore[attr-defined]

    wrapper.last_elapsed_ms = 0.0  # type: ignore[attr-defined]
    return wrapper
