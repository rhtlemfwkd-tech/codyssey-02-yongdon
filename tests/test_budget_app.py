"""codyssey-02-yongdon 단위 및 CLI 통합 테스트 (표준 라이브러리 unittest)."""

from __future__ import annotations

import inspect
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from budget_app.models import BudgetAppError, DEFAULT_CATEGORIES
from budget_app.repository import replace_atomic
from budget_app.service import BudgetService

REPO_ROOT = Path(__file__).resolve().parent.parent


def run_cli(*args: str, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "budget_app", *args],
        cwd=str(REPO_ROOT),
        input=input_text,
        text=True,
        capture_output=True,
        check=False,
    )


class BudgetServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        self.svc = BudgetService(self.data_dir)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_initializes_three_files_and_default_categories(self) -> None:
        created = self.svc.initialize()
        self.assertEqual(
            set(created),
            {"transactions.jsonl", "categories.jsonl", "budgets.jsonl"},
        )
        self.assertEqual(self.svc.list_categories(), list(DEFAULT_CATEGORIES))

    def test_crud_and_persistence_across_instances(self) -> None:
        tx1 = self.svc.add_transaction(
            tx_date="2024-01-15",
            tx_type="expense",
            category="food",
            amount=15000,
            memo="점심 김치찌개",
            tags="meal,work",
        )
        tx2 = self.svc.add_transaction(
            tx_date="2024-01-16",
            tx_type="income",
            category="salary",
            amount=3000000,
            memo="월급",
            tags="fixed",
        )
        self.assertEqual(tx1.id, "TX-000001")
        self.assertEqual(tx2.id, "TX-000002")

        fresh = BudgetService(self.data_dir)
        latest = fresh.list_latest(limit=1)
        self.assertEqual([t.id for t in latest], ["TX-000002"])

        updated = fresh.update_transaction("TX-000001", amount=18000, memo="특식")
        self.assertEqual(updated.amount, 18000)
        self.assertEqual(updated.memo, "특식")

        deleted = fresh.delete_transaction("TX-000002")
        self.assertEqual(deleted.id, "TX-000002")
        self.assertEqual([t.id for t in fresh.list_latest(limit=10)], ["TX-000001"])

    def test_streaming_generators(self) -> None:
        self.svc.initialize()
        self.assertTrue(inspect.isgenerator(self.svc.transactions.iter_transactions()))
        self.assertTrue(inspect.isgenerator(self.svc.iter_filtered()))

    def test_search_filters(self) -> None:
        self.svc.add_transaction(
            tx_date="2024-01-10", tx_type="expense", category="food", amount=9000, memo="커피", tags="cafe,morning"
        )
        self.svc.add_transaction(
            tx_date="2024-01-15", tx_type="expense", category="transport", amount=20000, memo="지하철", tags="commute"
        )
        self.svc.add_transaction(
            tx_date="2024-01-20", tx_type="income", category="salary", amount=100000, memo="보너스", tags="work"
        )

        self.assertEqual(len(self.svc.search(date_from="2024-01-12", date_to="2024-01-20")), 2)
        self.assertEqual(len(self.svc.search(category="food")), 1)
        self.assertEqual(len(self.svc.search(tx_type="income")), 1)
        self.assertEqual(len(self.svc.search(query="커")), 1)
        self.assertEqual(len(self.svc.search(tag="morning")), 1)

    def test_summary_budget_usage_and_over_warning(self) -> None:
        empty = self.svc.summary("2024-05")
        self.assertEqual(empty.count, 0)

        self.svc.add_transaction(
            tx_date="2024-01-01", tx_type="income", category="salary", amount=3000000, memo="월급"
        )
        self.svc.add_transaction(
            tx_date="2024-01-05", tx_type="expense", category="rent", amount=500000, memo="월세"
        )
        self.svc.add_transaction(
            tx_date="2024-01-06", tx_type="expense", category="food", amount=200000, memo="장보기"
        )
        self.svc.set_budget("2024-01", 600000)
        report = self.svc.summary("2024-01", top=2)
        self.assertEqual(report.total_income, 3000000)
        self.assertEqual(report.total_expense, 700000)
        self.assertEqual(report.balance, 2300000)
        self.assertTrue(report.budget_exceeded)
        self.assertAlmostEqual(report.budget_usage_pct or 0.0, 116.6666, places=2)
        self.assertEqual(report.top_expenses, [("rent", 500000), ("food", 200000)])

    def test_category_remove_blocks_when_in_use(self) -> None:
        self.svc.add_category("hobby")
        self.svc.add_transaction(
            tx_date="2024-02-01", tx_type="expense", category="hobby", amount=30000, memo="보드게임"
        )
        with self.assertRaises(BudgetAppError) as ctx:
            self.svc.remove_category("hobby")
        self.assertIn("1건", ctx.exception.reason)

        self.svc.delete_transaction("TX-000001")
        self.svc.remove_category("hobby")
        self.assertNotIn("hobby", self.svc.list_categories())

    def test_export_import_csv_roundtrip_and_skip_invalid(self) -> None:
        self.svc.add_transaction(
            tx_date="2024-03-01", tx_type="expense", category="food", amount=12000, memo="점심", tags="a,b"
        )
        csv_path = self.data_dir / "out.csv"
        exported = self.svc.export_csv(csv_path, month="2024-03")
        self.assertEqual(exported, 1)

        with self.assertRaises(BudgetAppError):
            self.svc.export_csv(self.data_dir / "bad.csv")

        mixed_csv = self.data_dir / "mixed.csv"
        mixed_csv.write_text(
            "date,type,category,amount,memo,tags\n"
            "2024-03-02,expense,transport,1500,버스,commute\n"
            "2024-13-40,expense,food,1000,잘못된날짜,\n"
            "2024-03-03,expense,unknown_cat,1000,없는카테고리,\n"
            "2024-03-04,expense,food,-500,음수금액,\n",
            encoding="utf-8",
        )
        result = self.svc.import_csv(mixed_csv)
        self.assertEqual(result.imported, 1)
        self.assertEqual(result.skipped, 3)

    def test_validation_errors(self) -> None:
        with self.assertRaises(BudgetAppError):
            self.svc.add_transaction(tx_date="2024-13-40", tx_type="expense", category="food", amount=1000)
        with self.assertRaises(BudgetAppError):
            self.svc.add_transaction(tx_date="2024-01-01", tx_type="expense", category="food", amount=-500)
        with self.assertRaises(BudgetAppError):
            self.svc.add_transaction(tx_date="2024-01-01", tx_type="expense", category="food", amount=0)
        with self.assertRaises(BudgetAppError):
            self.svc.add_transaction(tx_date="2024-01-01", tx_type="refund", category="food", amount=1000)
        with self.assertRaises(BudgetAppError):
            self.svc.add_transaction(tx_date="2024-01-01", tx_type="expense", category="nope", amount=1000)
        with self.assertRaises(BudgetAppError):
            self.svc.delete_transaction("TX-999999")

    def test_atomic_replace_preserves_original_on_error(self) -> None:
        target = self.data_dir / "atomic.jsonl"
        target.write_text('{"ok": true}\n', encoding="utf-8")

        def broken_writer(fh) -> None:
            fh.write('{"partial": ')
            raise RuntimeError("boom")

        with self.assertRaises(RuntimeError):
            replace_atomic(target, broken_writer)

        self.assertEqual(target.read_text(encoding="utf-8"), '{"ok": true}\n')
        leftovers = list(self.data_dir.glob("*.tmp"))
        self.assertEqual(leftovers, [])

    def test_backup_creates_timestamped_copy(self) -> None:
        self.svc.add_transaction(tx_date="2024-01-01", tx_type="expense", category="food", amount=5000)
        backup_dir = self.svc.backup()
        self.assertTrue((backup_dir / "transactions.jsonl").exists())
        self.assertTrue((backup_dir / "categories.jsonl").exists())
        self.assertTrue((backup_dir / "budgets.jsonl").exists())


class BudgetCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_cli_global_flag_positions_and_interactive_add(self) -> None:
        res = run_cli(
            "--data-dir",
            self.data_dir,
            "add",
            input_text="2024-13-40\n2024-01-15\nexpense\nfood\n15000\n점심\nmeal\n",
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("[저장 완료] id=TX-000001", res.stdout)
        self.assertIn("[오류]", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

        listed = run_cli("list", "--data-dir", self.data_dir, "--limit", "5", "--verbose")
        self.assertEqual(listed.returncode, 0, msg=listed.stderr)
        self.assertIn("TX-000001", listed.stdout)
        self.assertIn("[LOG ", listed.stderr)

    def test_cli_error_exit_code_and_no_traceback(self) -> None:
        res = run_cli("delete", "--data-dir", self.data_dir, "--id", "TX-999999")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("[오류]", res.stderr)
        self.assertIn("[힌트]", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_cli_help_works(self) -> None:
        for sub in ([], ["add"], ["list"], ["search"], ["update"], ["delete"], ["summary"], ["budget"], ["category"], ["export"], ["import"], ["backup"]):
            res = run_cli(*sub, "--help")
            self.assertEqual(res.returncode, 0, msg=f"{sub}: {res.stderr}")


if __name__ == "__main__":
    unittest.main()
