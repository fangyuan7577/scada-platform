"""Repository text encoding check (ASCII-only output, offline, no third-party deps).

Exit code 0 = all checked text files decode as UTF-8 and contain no U+FFFD
replacement characters or Unicode private-use code points (U+E000..U+F8FF).
Usage: python scripts/check_encoding.py [repo_root]
"""
from __future__ import annotations

import pathlib
import sys


def _files(root: pathlib.Path):
    patterns = ["src/**/*.py", "tests/**/*.py", "scripts/*.py", "app.py",
                "*.md", "docs/*.md", ".github/workflows/*.yml"]
    for pat in patterns:
        for p in sorted(root.glob(pat)):
            if p.is_file():
                yield p


def main() -> int:
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent
    bad = []
    count = 0
    for p in _files(root):
        count += 1
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            bad.append((p, f"not utf-8: {exc.reason}"))
            continue
        if "\ufffd" in text:
            bad.append((p, "contains U+FFFD replacement character"))
        hit = [hex(ord(c)) for c in text if 0xE000 <= ord(c) <= 0xF8FF]
        if hit:
            bad.append((p, f"contains {len(hit)} private-use code points"))
    if bad:
        for p, why in bad:
            rel = p.relative_to(root).as_posix()
            print(f"[encoding] FAIL {rel}: {why}")
        return 1
    print(f"[encoding] OK: {count} files checked, all UTF-8, no U+FFFD / private-use chars")
    return 0


if __name__ == "__main__":
    sys.exit(main())
