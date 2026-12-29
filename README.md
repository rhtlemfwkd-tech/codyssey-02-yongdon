# codyssey-02-yongdon — 나만의 용돈 기입장

Python 표준 라이브러리만으로 구현한 파일 기반 콘솔 가계부 프로그램입니다.
`add`, `list`, `search`, `summary`, `budget`, `category`, `update`, `delete`, `export`, `import` 10가지 필수 기능과 보너스 기능 `backup`을 제공합니다.

> **교육용 사이트**: 설계 의도와 7개 결정(D1~D7)을 인터랙티브로 설명하는 단일 HTML 페이지 — [https://rhtlemfwkd-tech.github.io/codyssey-02-yongdon/education/](https://rhtlemfwkd-tech.github.io/codyssey-02-yongdon/education/) (소스: `docs/education/index.html`)

## 기술 스택

| 구분 | 내용 |
| --- | --- |
| 언어 / 버전 | Python 3.10 이상 |
| 외부 패키지 | 없음 — 표준 라이브러리 전용 |
| 저장 포맷 | 내부 영속 저장 JSONL 3파일, 외부 교환 CSV |
| 핵심 표준 라이브러리 | `argparse` (명령 파싱), `json` (JSONL 직렬화), `csv` (내보내기/가져오기), `dataclasses` (데이터 모델), `heapq` (상위 N건 유지), `tempfile` + `os` (`fsync`/`os.replace` 원자적 교체), `functools.wraps` (데코레이터), `unicodedata` (한글 폭 정렬), `datetime` (날짜·시각), `shutil` (백업) |
| 아키텍처 | 단방향 네 계층: `cli` → `service` → `repository` → `models` |

## 빠른 시작 (Windows, PowerShell)

외부 패키지 설치는 필요 없습니다. Python 3.10 이상만 있으면 됩니다.

### 1. Git 설치 (Windows)

- https://git-scm.com/download/win 에서 **64-bit Git for Windows** 설치 파일을 받아 설치합니다.
- 설치 마법사는 대부분 기본값으로 “Next”를 눌러 진행하면 됩니다. PATH 관련 화면이 나오면 **“Git from the command line and also from 3rd-party software”**를 선택하세요.
- 설치 후 PowerShell에서 다음 명령으로 확인합니다.

```powershell
git --version
```

### 2. Python 설치

- https://www.python.org/downloads/ 에서 **Windows installer**를 받아 설치합니다.
- 설치 마법사에서 **“Add python.exe to PATH”**를 체크합니다.
- Python Launcher(`py`)가 함께 설치됩니다. `python`이 Microsoft Store 스텁으로 열리면 아래에서 `py -3`를 사용하세요.

### 3. 저장소 받기

```powershell
git clone https://github.com/rhtlemfwkd-tech/codyssey-02-yongdon.git
Set-Location ".\codyssey-02-yongdon"
```

### 4. 실행

```powershell
$env:PYTHONUTF8 = "1"
py -3 --version
py -3 -m budget_app --help
py -3 -m budget_app add
py -3 -m budget_app list --limit 5
py -3 -m budget_app summary --month 2024-01 --top 3
```

- `$env:PYTHONUTF8 = "1"`은 한글 입출력이 깨지지 않게 하는 설정입니다.
- 테스트를 돌리려면 `py -3 -m unittest discover -s tests -v`를 실행합니다.
- 기본 데이터는 실행 폴더 아래 `data` 폴더에 자동 생성됩니다.

## 프로그램 구조

```mermaid
flowchart TD
    User["사용자 (터미널)"] --> Main["budget_app/__main__.py<br/>진입점"]
    Main --> CLI["cli.py<br/>argparse 파싱 · 대화형 입력 · 출력 · 종료 코드"]
    CLI --> Formatter["formatter.py<br/>한글 폭 정렬 출력"]
    CLI --> Decorators["decorators.py<br/>@handle_cli_errors · @measure_time"]
    CLI --> Service["service.py<br/>검증 · 검색 · 요약 · CSV 입출력"]
    Service --> Decorators
    Service --> Repository["repository.py<br/>파일 입출력 · 스트리밍 · 원자적 교체 · 백업"]
    Repository --> Models["models.py<br/>Transaction · BudgetAppError · 검증 함수"]
    Service --> Models
    Repository --> Data["data/<br/>transactions.jsonl<br/>categories.jsonl<br/>budgets.jsonl"]
```

- 의존 방향은 **한 방향**으로만 흐릅니다: `cli` → `service` → `repository` → `models`.
- `cli`는 화면과 입력을, `service`는 업무 규칙을, `repository`는 파일 저장을, `models`는 데이터 모양과 검증 규칙을 맡습니다.
- `decorators`는 예외 변환·시간 측정을 함수 바깥에 감싸는 공통 처리입니다.

## 실행 환경 및 방법 (Linux / macOS)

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

### `--data-dir` 사용법

`--data-dir`는 **데이터 파일이 저장될 폴더**를 바꾸는 전역 옵션입니다. 모든 명령에 쓸 수 있고, 명령어 **앞이나 뒤**에 둘 다 붙일 수 있습니다.

```powershell
# 명령어 앞 (PowerShell)
py -3 -m budget_app --data-dir .\mydata list --limit 5

# 명령어 뒤
py -3 -m budget_app list --data-dir .\mydata --limit 5
```

```bash
# Linux / macOS
python3 -m budget_app --data-dir ./mydata list --limit 5
```

- **기본값**: `--data-dir`을 생략하면 `./data`를 사용합니다.
- **상대 경로**: 실행 중인 현재 폴더를 기준으로 해석됩니다. 예를 들어 프로젝트 폴더에서 `.\mydata`를 쓰면 프로젝트 폴더 아래 `mydata`가 됩니다.
- **절대 경로**: Windows에서는 공백이 있는 경로를 따옴표로 감싸세요. 예: `py -3 -m budget_app --data-dir "C:\Users\rhtle\Desktop\mydata" list`
- **폴더 자동 생성**: 지정한 폴더가 없어도 처음 실행할 때 폴더와 세 JSONL 파일이 자동으로 생성됩니다.
- **전환 주의**: `--data-dir`을 바꾸면 그 폴더의 데이터만 읽고 씁니다. 테스트용 데이터와 실제 데이터를 분리할 때 유용합니다.

### `--verbose` 사용법

`--verbose`는 값을 받지 않는 전역 스위치입니다. 명령어 **앞이나 뒤**에 붙이면, 실행 로그를 `stderr`로 추가로 출력합니다. 결과 자체는 평소와 같고, 로그만 더 나옵니다.

```powershell
# 명령어 뒤 (PowerShell)
py -3 -m budget_app list --limit 5 --verbose

# --data-dir와 함께
py -3 -m budget_app --data-dir .\mydata list --limit 5 --verbose
```

```bash
# Linux / macOS
python3 -m budget_app list --limit 5 --verbose
```

`--verbose`를 켜면 다음이 `stderr`로 출력됩니다.

- **처음 실행 시**: 데이터 파일이 새로 만들어지면 `[초기화] 생성됨: transactions.jsonl, categories.jsonl, budgets.jsonl`
- **모든 명령 종료 시**: `[LOG YYYY-MM-DD HH:MM:SS] <명령어> (<소요 시간>ms)` — 오류로 끝난 경우에도 출력됩니다.

```text
[LOG 2026-12-28 14:30:00] list (12.3ms)
```

- 기본적으로는 꺼져 있습니다. 실행 시간을 재거나 처음 실행 시 파일 생성 여부를 확인할 때 사용합니다.
- 로그는 `stderr`에 나가므로, 정상 결과(`stdout`)만 파일로 리다이렉트해도 로그가 섞이지 않습니다.

### 저장 포맷 선택 근거: JSONL vs CSV

내부 영속 저장 포맷으로 **JSONL**을 선택하고, **CSV**는 외부 도구(스프레드시트 등) 교환용 `export`/`import` 인터페이스로만 분리했습니다.

| 비교 항목 | JSONL (내부 저장 채택) | CSV (입출력 교환용) |
| --- | --- | --- |
| **레코드 구조 표현** | 정수(`amount`), 배열(`tags`), 문자열(`memo`) 타입을 그대로 보존 | 모든 값이 문자열로 직렬화되어 읽기 시마다 타입 재파싱 필요 |
| **중첩/다중 값(`tags`)** | `["meal", "work"]` JSON 배열로 손실 없이 저장 | 쉼표(`,`)가 구분자와 충돌해 별도 규칙·이스케이프 필요 |
| **단건 추가(`add`)** | 파일 끝에 1줄 `append`만 수행 (헤더·전체 재작성 불필요) | 첫 행 헤더 관리 필요, 스키마 변경 시 기존 행과 열 개수 불일치 |
| **특수문자(쉼표·줄바꿈·따옴표)** | `json.dumps`가 자동 이스케이프하여 한 줄 = 한 레코드 불변 | 메모에 줄바꿈·따옴표가 들어가면 단순 행 단위 분할 불가 |
| **스트리밍 처리** | 줄마다 독립적으로 `json.loads()` 가능 (`iter_transactions`) | `csv.DictReader`에 헤더 매핑과 멀티라인 인용 상태가 결합 |
| **도메인 확장성** | 선택 필드 추가 시 구버전 레코드도 기본값으로 호환 | 컬럼 추가 시 전체 파일 헤더 재작성 필요 |
| **외부 호환성(엑셀 등)** | 사람이 읽기엔 편하나 엑셀 직접 열기 불편 | 스프레드시트·BI 도구에서 바로 열람 가능 |

**선택 이유 요약:** `tags` 배열·정수 금액·자유 텍스트 메모를 다루는 가계부 도메인에서는 **단건 추가 안정성, 타입 보존, 줄 단위 스트리밍, 스키마 확장성**이 핵심이므로 내부 저장소는 **JSONL**로 고정했습니다. 반대로 외부 협업·열람 요구는 스펙에 고정된 6컬럼 **UTF-8 CSV**(`export`/`import`)로 충족합니다.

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

## 명령 인자표 및 올바른 사용법

인자가 틀리면 스택 트레이스 대신 `[오류]`와 `[힌트]`가 출력되고 종료 코드 `2`로 끝납니다. 어떤 인자가 필수인지 헷갈리면 해당 명령 뒤에 `--help`를 붙여 확인하세요. 예: `python3 -m budget_app budget set --help`

| 명령 | 필수 인자 | 선택 인자 | 올바른 예시 |
| --- | --- | --- | --- |
| `add` | 없음 (대화형 입력) | `--data-dir`, `--verbose` | `python3 -m budget_app add` |
| `list` | 없음 | `--limit` (기본 20) | `python3 -m budget_app list --limit 5` |
| `search` | 없음 | `--from`, `--to`, `--category`, `--type`, `--q`, `--tag`, `--limit` | `python3 -m budget_app search --from 2024-01-01 --to 2024-01-31 --category food --type expense --q 점심 --tag meal` |
| `update` | `--id` + 수정할 필드 최소 1개 | `--date`, `--type`, `--category`, `--amount`, `--memo`, `--tags` | `python3 -m budget_app update --id TX-000001 --amount 18000 --memo "점심 특식"` |
| `delete` | `--id` | — | `python3 -m budget_app delete --id TX-000001` |
| `summary` | `--month` | `--top` (기본 5) | `python3 -m budget_app summary --month 2024-01 --top 3` |
| `budget set` | `--month`, `--amount` | — | `python3 -m budget_app budget set --month 2024-01 --amount 500000` |
| `budget get` | 없음 (`--month` 생략 시 전체 조회) | `--month` | `python3 -m budget_app budget get --month 2024-01` |
| `category add` | 없음 (`--name` 생략 시 대화형 입력) | `--name` | `python3 -m budget_app category add --name cafe` |
| `category list` | 없음 | — | `python3 -m budget_app category list` |
| `category remove` | 없음 (`--name` 생략 시 대화형 입력) | `--name` | `python3 -m budget_app category remove --name cafe` |
| `export` | `--out` + 조건(`--month` 또는 `--from`/`--to` 중 하나) | `--month`, `--from`, `--to` | `python3 -m budget_app export --out export.csv --month 2024-01` |
| `import` | `--from` (CSV 경로) | — | `python3 -m budget_app import --from import.csv` |
| `backup` | 없음 | — | `python3 -m budget_app backup` |

### 자주 틀리는 경우 (틀린 예시 → 올바른 예시)

```bash
# 틀림: budget 뒤에 set/get이 없음
python3 -m budget_app budget
# 올바름
python3 -m budget_app budget set --month 2024-01 --amount 500000
python3 -m budget_app budget get --month 2024-01

# 틀림: --amount 누락
python3 -m budget_app budget set --month 2024-01
# 올바름
python3 -m budget_app budget set --month 2024-01 --amount 500000

# 틀림: --month 누락
python3 -m budget_app summary --top 3
# 올바름
python3 -m budget_app summary --month 2024-01 --top 3

# 틀림: --id만 있고 수정할 필드가 없음
python3 -m budget_app update --id TX-000001
# 올바름
python3 -m budget_app update --id TX-000001 --amount 18000

# 틀림: export 조건이 없음
python3 -m budget_app export --out export.csv
# 올바름
python3 -m budget_app export --out export.csv --month 2024-01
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

### 10만 건 확장성 실측 및 병목·개선안

`transactions.jsonl` **100,000건(13.38 MiB)** 합성 데이터를 대상으로 현재 구현을 `time.perf_counter()` 및 `tracemalloc`(Python 힙 피크)으로 실측한 결과입니다.

| 연산 | 실측 시간 | 피크 Python 메모리 | 시간/메모리 특성 |
| --- | ---: | ---: | --- |
| `list_latest(limit=10)` | `2,042.8 ms` | `0.17 MiB` (`176.3 KiB`) | `O(N)` 시간 / `O(limit)` 메모리 |
| `search(category="food", type="expense", limit=10)` | `1,620.6 ms` | `0.17 MiB` (`177.1 KiB`) | `O(N)` 시간 / `O(limit)` 메모리 |
| `search(category="food", type="expense", limit=None)` | `1,254.2 ms` | `10.40 MiB` (`10,648.5 KiB`, 20,000건) | `O(N log K)` 시간 / `O(K)` 메모리 |
| `summary(month="2023-06", top=5)` | `1,192.8 ms` | `0.17 MiB` (`172.8 KiB`, 8,333건) | `O(N)` 시간 / `O(카테고리 수)` 메모리 |
| `next_id()` (`add`마다 호출) | `1,169.0 ms` | `0.17 MiB` (`171.8 KiB`) | `O(N)` 시간 / `O(1)` 메모리 |
| `update_transaction(TX-050000)` | `3,387.9 ms` | `44.92 MiB` (`46,001.7 KiB`) | `O(N)` 시간 / `O(N)` 메모리 |
| `delete_transaction(TX-050000)` | `3,529.8 ms` | `44.82 MiB` (`45,899.4 KiB`) | `O(N)` 시간 / `O(N)` 메모리 |

#### 확인된 병목 4가지
1. **조회·집계 전수 스캔(`O(N)`)**: 색인이 없어 `list`/`search`/`summary`가 매번 13.38 MiB 전체를 읽어 JSON 파싱과 `Transaction.from_dict()` 검증을 반복합니다 (`1.2~2.0s`).
2. **`next_id()` 전수 스캔**: `add`할 때마다 최대 ID를 구하려 전체 파일을 순회하므로, 10만 건 환경에 CSV `M`건을 `import`하면 `O(M × N)`으로 급격히 느려집니다.
3. **`update`/`delete` 메모리 버퍼링(`O(N)`)**: 현재 `new_rows`/`remaining` 리스트에 10만 건 객체를 모두 담은 뒤 `rewrite_all()`을 호출해 피크 메모리가 **44.8~44.9 MiB**까지 증가합니다.
4. **`--limit` 없는 `search`**: 조건에 맞는 모든 레코드를 `sorted()`에 적재하므로 일치 건수(`K`)가 커지면 메모리가 비례 증가합니다(2만 건 기준 `10.40 MiB`).

#### 단계별 개선안 (표준 라이브러리 기준)
1. **단기 (파일 기반 유지, 변경 최소)**
   - **ID 시퀀스 메타 파일(`meta.json`)**: 마지막 발급 번호를 별도 저장해 `next_id()`를 `O(N) → O(1)`로 단축 (복구 시 1회 스캔으로 재계산).
   - **`update`/`delete` 직접 스트리밍 재작성**: 중간 리스트 없이 `iter_transactions()`에서 읽어 임시 파일로 즉시 기록(`replace_atomic`)하면 피크 메모리를 `44.9 MiB → ~0.2 MiB` 수준으로 축소 가능.
2. **중기 (조회 성능 개선)**
   - **월별 파티셔닝(`transactions/YYYY-MM.jsonl`)**: `summary --month`와 기간 검색(`--from`/`--to`)에서 대상 월 파일만 열어 I/O 범위를 수십 분의 1로 축소.
   - **사이드카 색인 파일**: `(id → 파일 오프셋)`, `(date, category, type → 오프셋)` 경량 색인을 유지해 `seek()`로 단건 조회·수정 대상 위치에 즉시 접근 (수정·삭제 시 색인 재구축 필요).
3. **장기 (10만 건 이상 본격 운영)**
   - **표준 라이브러리 `sqlite3` 저장소 교체**: `repository.py` 계층만 교체하면 `cli`/`service`/`models`를 거의 건드리지 않고 `(date, id)`, `(category, type, date)` B-Tree 복합 색인, `FTS5` 메모 키워드 검색, ACID 트랜잭션 기반 단건 `UPDATE`/`DELETE`를 확보할 수 있습니다.

## 테스트 실행

```bash
python3 -m unittest discover -s tests -v
```
