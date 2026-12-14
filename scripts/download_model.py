#!/usr/bin/env python3
"""Download the Big-Lama TorchScript model used by the cleanup script."""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import urllib.request
from pathlib import Path


MODEL_URL = (
    "https://github.com/Sanster/models/releases/download/"
    "add_big_lama/big-lama.pt"
)
EXPECTED_SIZE = 205_669_692
DEFAULT_DESTINATION = (
    Path(__file__).resolve().parent.parent / "models" / "big-lama.pt"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--destination",
        type=Path,
        default=DEFAULT_DESTINATION,
        help="Model path (default: models/big-lama.pt beside this skill).",
    )
    parser.add_argument("--url", default=MODEL_URL)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing file after a verified download.",
    )
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    args = parse_args()
    destination = args.destination.expanduser().resolve()

    if destination.is_file() and not args.force:
        size = destination.stat().st_size
        if size == EXPECTED_SIZE:
            print(f"Model already present: {destination}")
            print(f"SHA256: {sha256(destination)}")
            return 0
        raise SystemExit(
            f"Existing model has an unexpected size ({size} bytes). "
            "Use --force to replace it."
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".partial")
    request = urllib.request.Request(
        args.url,
        headers={"User-Agent": "download-clean-video-collection/1.0"},
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            with temporary.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)

        size = temporary.stat().st_size
        if size != EXPECTED_SIZE:
            raise ValueError(
                f"Downloaded model has {size} bytes; expected {EXPECTED_SIZE}."
            )
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    print(f"Downloaded model to {destination}")
    print(f"SHA256: {sha256(destination)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        sys.exit(130)
