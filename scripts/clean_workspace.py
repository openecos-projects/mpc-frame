#!/usr/bin/env python3
"""Clean private build trees and Python caches while keeping inputs and releases."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'user-kit/scripts'))
from clean import clean_generated


def clean_workspace(root: Path, *, dry_run=False):
    root = root.resolve()
    build = root / 'build'
    # Earlier versions put real handoffs directly under build/. Do not silently
    # erase those when an existing checkout upgrades its cleanup command.
    if build.is_dir() and not build.is_symlink():
        for path in sorted(build.iterdir()):
            if not path.is_symlink() and (path / 'tapeout.lock.json').is_file():
                raise ValueError(f'move the existing handoff to dist/ before cleaning: {path}')
    return clean_generated(root, ('build', 'integration/reference/build', 'user-kit/build'),
                           ('scripts', 'integration/scripts', 'integration/tests',
                            'integration/reference/scripts', 'user-kit/scripts', 'user-kit/tests'),
                           dry_run=dry_run)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    try:
        clean_workspace(args.root, dry_run=args.dry_run)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'error: {exc}\n')


if __name__ == '__main__':
    main()
