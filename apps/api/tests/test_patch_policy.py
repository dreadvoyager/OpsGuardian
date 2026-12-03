import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from apps.api.app.patch_policy import (
    REGRESSION_PATH,
    SOURCE_PATH,
    PatchPolicyError,
    check_checkout_patch,
)

BASE_SHA = "a" * 40

# Trusted test-only fixture. Arbitrary candidates must never enter this harness.
REGRESSION = b"""from fastapi.testclient import TestClient

from services.checkout.src.config import CheckoutSettings
from services.checkout.src.main import create_app


def test_discount_regression():
    settings = CheckoutSettings(
        app_env="test", demo_mode=True, checkout_fault_mode="absent_discount"
    )
    client = TestClient(create_app(settings))
    payload = {"sku": "demo-widget", "unit_price_cents": 1000, "quantity": 2}
    absent = client.post("/checkout", json=payload)
    assert absent.status_code == 200, f"expected successful checkout, got {absent.status_code}"
    assert absent.json()["total_cents"] == 2000
    valid = client.post("/checkout", json={**payload, "discount_percent": 10})
    assert valid.status_code == 200 and valid.json()["total_cents"] == 1800
    assert client.post("/checkout", json={**payload, "discount_percent": 101}).status_code == 422
"""


@pytest.mark.parametrize(
    "forbidden", [".github/workflows/ci.yml", "../main.py", "/absolute/main.py"]
)
def test_patch_policy_rejects_forbidden_path(forbidden: str) -> None:
    with pytest.raises(PatchPolicyError, match="forbidden path"):
        check_checkout_patch(
            BASE_SHA,
            {SOURCE_PATH: b"x = 1\n"},
            {SOURCE_PATH: b"x = 2\n", REGRESSION_PATH: REGRESSION, forbidden: b"x = 3\n"},
        )


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        (b"\x00\n", "Binary"),
        (b"\xff\n", "UTF-8"),
        (b"x = 2", "newline"),
        (b"x = 2\n" * 301, "changed line limit"),
        (b"# sk-" + b"a" * 30 + b"\n", "Credential"),
    ],
)
def test_patch_policy_rejects_unsafe_contents(contents: bytes, message: str) -> None:
    with pytest.raises(PatchPolicyError, match=message):
        check_checkout_patch(
            BASE_SHA,
            {SOURCE_PATH: b"x = 1\n"},
            {SOURCE_PATH: contents, REGRESSION_PATH: REGRESSION},
        )


def test_patch_policy_requires_pinned_base_and_regression() -> None:
    base = {SOURCE_PATH: b"x = 1\n"}
    result = {SOURCE_PATH: b"x = 2\n"}
    with pytest.raises(PatchPolicyError, match="immutable"):
        check_checkout_patch("HEAD", base, result)
    with pytest.raises(PatchPolicyError, match="new regression"):
        check_checkout_patch(BASE_SHA, base, result)


def test_trusted_fixture_regression_fails_on_base_and_passes_with_checked_patch(
    tmp_path: Path,
) -> None:
    git = shutil.which("git")
    assert git is not None
    repository = Path(__file__).resolve().parents[3]

    def run(*args: str, cwd: Path, data: bytes | None = None) -> subprocess.CompletedProcess:
        # Fixed commands and a scrubbed environment. Only the literal fixture is executed.
        return subprocess.run(  # noqa: S603 - argv contains no untrusted commands
            args,
            cwd=cwd,
            input=data,
            capture_output=True,
            timeout=20,
            check=False,
            env={"PYTHONUTF8": "1"},
        )

    def git_read(*args: str) -> bytes:
        result = run(git, *args, cwd=repository)
        assert result.returncode == 0, result.stderr.decode()
        return result.stdout

    sha = git_read("rev-parse", "HEAD").decode().strip()
    files = (
        "services/__init__.py",
        "services/checkout/__init__.py",
        *git_read("ls-tree", "-r", "--name-only", sha, "--", "services/checkout/src")
        .decode()
        .splitlines(),
    )
    base = {path: git_read("show", f"{sha}:{path}") for path in files}
    original = b"discount = request.discount_percent / Decimal(100)  # type: ignore[operator]"
    assert base[SOURCE_PATH].count(original) == 1
    candidate = {
        **base,
        SOURCE_PATH: base[SOURCE_PATH].replace(original, b"discount = Decimal(0)", 1),
        REGRESSION_PATH: REGRESSION,
    }
    checked = check_checkout_patch(sha, base, candidate)
    assert checked.sha256 == check_checkout_patch(sha, base, candidate).sha256
    for path, contents in base.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)

    # Use the same trusted test on both sides, independently of candidate reporting.
    harness = tmp_path / "trusted_regression.py"
    harness.write_bytes(REGRESSION + b"\ntest_discount_regression()\n")
    command = (
        sys.executable,
        "-I",
        "-c",
        (
            "import runpy, sys; sys.path.insert(0, '.'); "
            "runpy.run_path('trusted_regression.py', run_name='__main__')"
        ),
    )
    red = run(*command, cwd=tmp_path)
    assert red.returncode != 0
    assert b"expected successful checkout, got 500" in red.stderr
    applied = run(git, "apply", "-", cwd=tmp_path, data=checked.diff.encode("utf-8"))
    assert applied.returncode == 0, applied.stderr.decode()
    assert (tmp_path / REGRESSION_PATH).read_bytes() == REGRESSION
    green = run(*command, cwd=tmp_path)
    assert green.returncode == 0, green.stderr.decode()
