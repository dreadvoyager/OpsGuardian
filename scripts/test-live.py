"""Run local project checks and publish structured progress to the dashboard."""

import fcntl
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest

MAX_TEST_DETAILS = 300
STEPS = ("lint", "security", "backend", "frontend")
COMMANDS = {
    "lint": ("make", "lint"),
    "security": ("make", "security"),
    "frontend": ("npm", "--prefix", "apps/web", "run", "build"),
}


def now() -> str:
    return datetime.now(UTC).isoformat()


class TestProgress:
    def __init__(self, folder: Path) -> None:
        self.path = folder / "report.json"
        self.run_id = str(uuid4())
        self.started = now()
        self.status = "running"
        self.completed: str | None = None
        self.checks = dict.fromkeys(STEPS, "pending")
        self.tests: dict[str, dict[str, str | int]] = {}
        self.outcomes: dict[str, str] = {}

    def publish(self) -> None:
        counts = Counter(self.outcomes.values())
        snapshot = {
            "schema_version": 1,
            "run_id": self.run_id,
            "status": self.status,
            "started_at": self.started,
            "updated_at": now(),
            "completed_at": self.completed,
            "checks": [{"name": step, "status": status} for step, status in self.checks.items()],
            "collected": len(self.outcomes),
            **{key: counts[key] for key in ("passed", "failed", "skipped")},
            "tests": list(self.tests.values()),
        }
        temp = self.path.with_name(f".{self.run_id}.tmp")
        with temp.open("w", encoding="utf-8") as stream:
            json.dump(snapshot, stream, separators=(",", ":"))
        temp.chmod(0o444)
        temp.replace(self.path)

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        for number, item in enumerate(session.items, start=1):
            self.outcomes[item.nodeid] = "pending"
            group = item.path.stem.removeprefix("test_")
            name = item.name.split("[", 1)[0]
            if (
                len(self.tests) < MAX_TEST_DETAILS
                and re.fullmatch(r"[a-z][a-z0-9_]{0,99}", group)
                and re.fullmatch(r"test_[A-Za-z0-9_]{1,119}", name)
            ):
                self.tests[item.nodeid] = {
                    "id": number,
                    "group": group,
                    "name": name,
                    "status": "pending",
                }
        self.publish()

    def set_test(self, nodeid: str, status: str) -> None:
        if nodeid not in self.outcomes:
            return
        self.outcomes[nodeid] = status
        if nodeid in self.tests:
            self.tests[nodeid]["status"] = status
        self.publish()

    def pytest_runtest_logstart(self, nodeid: str) -> None:
        self.set_test(nodeid, "running")

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if (report.failed or report.skipped or report.when == "call") and self.outcomes.get(
            report.nodeid
        ) != "failed":
            self.set_test(report.nodeid, report.outcome)

    def run(self) -> int:
        try:
            for step in STEPS:
                self.checks[step] = "running"
                self.publish()
                if step == "backend":
                    code = pytest.main(["-v", "--cov", "--cov-report=term-missing"], plugins=[self])
                    if code == pytest.ExitCode.INTERRUPTED:
                        raise KeyboardInterrupt
                else:
                    try:
                        code = subprocess.run(COMMANDS[step], check=False).returncode  # noqa: S603
                    except FileNotFoundError as error:
                        print(error, file=sys.stderr)
                        code = 1
                self.checks[step] = "passed" if code == 0 else "failed"
            self.status = "failed" if "failed" in self.checks.values() else "passed"
            return int(self.status == "failed")
        except KeyboardInterrupt:
            self.status = "interrupted"
            return 130
        finally:
            if self.status == "running":
                self.status = "failed"
            self.completed = now()
            self.publish()


def main() -> int:
    folder = Path(__file__).resolve().parents[1] / ".local" / "verification"
    folder.parent.mkdir(mode=0o700, exist_ok=True)
    folder.mkdir(mode=0o755, exist_ok=True)
    folder.chmod(0o755)
    with (folder / ".lock").open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("A local verification run is already active.", file=sys.stderr)
            return 1
        os.chdir(folder.parents[1])
        return TestProgress(folder).run()


if __name__ == "__main__":
    sys.exit(main())
