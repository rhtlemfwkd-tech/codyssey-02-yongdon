# codyssey-02-yongdon — 나만의 용돈 기입장

Python 표준 라이브러리만으로 구현한 파일 기반 콘솔 가계부 프로그램입니다.
`add`, `list`, `search`, `summary`, `budget`, `category`, `update`, `delete`, `export`, `import` 10가지 필수 기능과 보너스 기능 `backup`을 제공합니다.

## 실행 환경 및 방법

- Python 3.10 이상 (외부 패키지 설치 불필요)
- 기본 실행 형식:

```bash
python3 -m budget_app <command> [options]
```

- 모든 명령과 하위 명령은 `--help` 옵션을 지원합니다.
- 모든 명령에 공통 옵션 `--data-dir <경로>`(기본값: `./data`), `--verbose`(실행 시각·소요 시간 로그 출력)를 사용할 수 있습니다.

## 저장 위치 및 형식 (3파일 분리)

기본 저장 폴더는 `./data`이며 `--data-dir`로 변경할 수 있습니다.
각 도메인은 독립된 **JSONL**(한 줄 = 한 JSON 객체, UTF-8) 파일로 영구 저장됩니다.

| 파일 | 역할 | 레코드 예시 |
| --- | --- | --- |
| `transactions.jsonl` | 수입/지출 거래 내역 | `{"id":"TX-000001","type":"expense","date":"2024-01-15","amount":15000,"category":"food","memo":"점심","tags":["meal"]}` |
| `categories.jsonl` | 등록된 카테고리 목록 | `{"name":"food"}` |
| `budgets.jsonl` | 월별 예산 설정 | `{"month":"2024-01","amount":500000}` |

### 고정 정책

1. **초기 실행**: 저장 파일이 없으면 자동 생성합니다. `categories.jsonl`이 없거나 비어 있으면 기본 카테고리(`food`, `transport`, `rent`, `salary`, `etc`)를 자동 생성합니다 (**안 A**).
2. **거래 수정(`update`)**: **옵션 기반**(**안 A**)으로 고정했습니다. (`update --id <id> [--date ...] [--type ...] [--category ...] [--amount ...] [--memo ...] [--tags ...]`)
3. **사용 중 카테고리 삭제**: 거래에서 1건 이상 참조 중인 카테고리는 삭제를 차단하고, 거래 수와 해결 힌트를 출력합니다.
4. **원자적 교체**: `update`, `delete`, 카테고리/예산 저장 시 같은 디렉토리의 임시 파일에 쓰고 `fsync` 후 `os.replace`로 교체해 파일 손상을 방지합니다.
5. **오류 처리**: 스택트레이스 대신 `[오류]` 원인과 `[힌트]` 해결 방법을 출력하며, 정상 종료 코드는 `0`, 오류 종료 코드는 비`0`입니다.

## 주요 명령 예시

### 거래 추가 (`add`, 대화형)

```bash
python3 -m budget_app add
# 날짜(YYYY-MM-DD): 2024-01-15
# 타입(income/expense): expense
# 등록된 카테고리: food, transport, rent, salary, etc
# 카테고리: food
# 금액(양수): 15000
# 메모(선택): 점심
# 태그(쉼표로 구분, 없으면 엔터): meal
# [저장 완료] id=TX-000001
```

잘못된 날짜(`2024-13-40`), 음수/0 금액, 미등록 카테고리 등은 원인과 힌트를 출력한 뒤 해당 항목만 다시 입력받습니다.

### 목록 조회 (`list`, 스트리밍 최신순)

```bash
python3 -m budget_app list --limit 10
```

### 검색 (`search`, 스트리밍 최신순)

```bash
python3 -m budget_app search --from 2024-01-01 --to 2024-01-31 --category food --type expense --q 점심 --tag meal
```

### 수정 / 삭제 (`update` / `delete`)

```bash
python3 -m budget_app update --id TX-000001 --amount 18000 --memo "점심 특식"
python3 -m budget_app delete --id TX-000001
```

### 예산 설정 / 조회 (`budget`) 및 월별 요약 (`summary`)

```bash
python3 -m budget_app budget set --month 2024-01 --amount 500000
python3 -m budget_app budget get --month 2024-01
python3 -m budget_app summary --month 2024-01 --top 3
```

### 카테고리 관리 (`category`)

```bash
python3 -m budget_app category add --name cafe
python3 -m budget_app category list
python3 -m budget_app category remove --name cafe
```

### CSV 내보내기 / 가져오기 (`export` / `import`)

```bash
python3 -m budget_app export --out export.csv --month 2024-01
python3 -m budget_app export --out range.csv --from 2024-01-01 --to 2024-01-31
python3 -m budget_app import --from import.csv
```

### 백업 생성 (`backup`, 보너스)

```bash
python3 -m budget_app backup
# [백업 완료] data/backups/20261222-153000
```

## import/export CSV 스키마

공통: UTF-8 인코딩, 첫 행 헤더 포함.

| column | required | 설명 |
| --- | --- | --- |
| `date` | Y | `YYYY-MM-DD` |
| `type` | Y | `income` 또는 `expense` |
| `category` | Y | 등록된 카테고리 이름 |
| `amount` | Y | 양수 정수 |
| `memo` | N | 문자열 |
| `tags` | N | 쉼표(`,`)로 구분된 문자열 |

`export`는 `--month YYYY-MM` 또는 `--from YYYY-MM-DD --to YYYY-MM-DD` 중 하나 이상의 조건을 필수로 요구합니다.
`import`는 행별로 서비스 검증 규칙을 재사용해 유효한 행만 등록하고, 잘못된 행은 건너뛰며 `imported`/`skipped` 건수를 출력합니다.

## 오류 출력 예시

```text
$ python3 -m budget_app delete --id TX-999999
[오류] 없는 데이터입니다: id=TX-999999
[힌트] list 명령으로 존재하는 거래 ID를 확인하세요.
```

## 아키텍처 및 설계 의도

단방향 의존성(`cli` → `service` → `repository` → `models`)으로 책임을 분리했습니다.

- `budget_app/models.py`: `Transaction`, `SummaryReport`, `ImportResult` dataclass, `BudgetAppError`, 입력 검증 함수
- `budget_app/repository.py`: 3개 JSONL 파일 입출력, `iter_transactions()` 제너레이터, `replace_atomic()` 원자적 교체, `create_backup()`
- `budget_app/service.py`: 공통 검증 규칙, 스트리밍 필터 파이프라인(`iter_filtered`), `list_latest` / `search` / `summary` / `update` / `delete` / CSV 입출력
- `budget_app/decorators.py`: `@handle_cli_errors`(스택트레이스 차단·종료 코드 변환), `@timed_log` / `@measure_time`(실행 로그·시간 측정)
- `budget_app/formatter.py`: 외부 라이브러리 없는 한글 폭 정렬 출력 포맷터
- `budget_app/cli.py`: `argparse` 파싱, 대화형 입력, 출력, 종료 코드 반환

### 핵심 기법 적용 이유

- **제너레이터 스트리밍**: `iter_transactions()`와 `iter_filtered()`가 파일을 한 줄씩 `yield`하며, `list_latest()`는 `heapq.nlargest`로 상위 `limit`건만 메모리에 유지합니다. 거래량이 커져도 전체 파일을 메모리에 적재하지 않습니다.
- **데코레이터 분리**: `@handle_cli_errors`와 `@measure_time`으로 예외 변환·시간 측정 같은 공통 관심사를 도메인 로직에서 분리하고 `functools.wraps`로 함수 시그니처를 보존합니다.
- **타입 힌트**: 모든 공개 함수·데이터 모델에 타입 힌트를 적용해 입출력 계약(`TxType`, `int`, `Path`, `Iterator[Transaction]` 등)을 코드 수준에서 명확히 했습니다.

## 테스트 실행

```bash
python3 -m unittest discover -s tests -v
```
