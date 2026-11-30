#!/usr/bin/env python3
import importlib.metadata
import sys


def normalize_version(value: str) -> str:
    return value[1:] if value.startswith("v") else value


def main() -> int:
    expected = normalize_version(sys.argv[1]) if len(sys.argv) > 1 else ""
    actual = importlib.metadata.version("bandcamp-player")
    if expected and normalize_version(actual) != expected:
        print(
            f"Version mismatch: package={actual}, tag={sys.argv[1]}",
            file=sys.stderr,
        )
        return 1
    print(f"Package version OK: {actual}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
