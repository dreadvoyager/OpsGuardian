"""Static gate for the checkout patch. Passing does not authorize execution."""

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from difflib import unified_diff

SOURCE_PATH = "services/checkout/src/main.py"
REGRESSION_PATH = "services/checkout/tests/regression/test_absent_discount.py"
MAX_FILE_BYTES = 32_768
MAX_CHANGED_LINES = 300
CREDENTIAL_PATTERN = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:sk-|ghp_)[a-zA-Z0-9_-]{20,}"
)


class PatchPolicyError(ValueError):
    """The candidate cannot proceed past the static gate."""


@dataclass(frozen=True)
class CheckedPatch:
    base_sha: str
    paths: tuple[str, ...]
    diff: str
    sha256: str


def decode_python_source(data: bytes) -> str:
    if len(data) > MAX_FILE_BYTES or b"\x00" in data:
        raise PatchPolicyError("Binary or oversized file")
    try:
        content = data.decode("utf-8")
    except UnicodeError:
        raise PatchPolicyError("Only UTF-8 source is allowed") from None
    if not content.endswith("\n") or "\r" in content:
        raise PatchPolicyError("Source must use LF and end with a newline")
    if CREDENTIAL_PATTERN.search(content):
        raise PatchPolicyError("Credential-like text is forbidden")
    return content


def check_checkout_patch(
    base_sha: str, base: Mapping[str, bytes], candidate: Mapping[str, bytes]
) -> CheckedPatch:
    """Compare complete, trusted file snapshots. Never read or run candidate paths.

    The snapshot collector must separately reject symlinks, submodules and mode
    changes. The narrow filename policy applies only to the current P0 fixture.
    """
    if re.fullmatch(r"[0-9a-f]{40}", base_sha) is None:
        raise PatchPolicyError("An immutable Git commit SHA is required")
    paths = tuple(
        sorted(
            path for path in base.keys() | candidate.keys() if base.get(path) != candidate.get(path)
        )
    )
    if any(path not in {SOURCE_PATH, REGRESSION_PATH} for path in paths):
        raise PatchPolicyError("Candidate changed a forbidden path")
    if set(paths) != {SOURCE_PATH, REGRESSION_PATH}:
        raise PatchPolicyError("A checkout fix and a new regression test are required")
    if SOURCE_PATH not in base or SOURCE_PATH not in candidate:
        raise PatchPolicyError("The existing checkout handler must remain present")
    if REGRESSION_PATH in base or REGRESSION_PATH not in candidate:
        raise PatchPolicyError("The candidate may only add the regression test")

    diff_parts: list[str] = []
    changed_lines = 0
    for path in paths:
        before = decode_python_source(base[path]) if path in base else ""
        after = decode_python_source(candidate[path])
        patch = list(
            unified_diff(
                [line + "\n" for line in before.split("\n")[:-1]],
                [line + "\n" for line in after.split("\n")[:-1]],
                fromfile=f"a/{path}" if path in base else "/dev/null",
                tofile=f"b/{path}",
            )
        )
        changed_lines += sum(line.startswith(("+", "-")) for line in patch[2:])
        diff_parts.append(f"diff --git a/{path} b/{path}\n")
        if path not in base:
            diff_parts.append("new file mode 100644\n")
        diff_parts.extend(patch)
    if changed_lines > MAX_CHANGED_LINES:
        raise PatchPolicyError("Candidate exceeds the changed line limit")
    diff = "".join(diff_parts)
    return CheckedPatch(base_sha, paths, diff, hashlib.sha256(diff.encode("utf-8")).hexdigest())
