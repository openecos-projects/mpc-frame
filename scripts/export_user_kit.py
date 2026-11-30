#!/usr/bin/env python3
"""Export only the explicitly listed public kit, with no integration history."""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from generated_output import output_transaction


def resolve_child(root: Path, value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or '..' in path.parts:
        raise ValueError(f"invalid relative path: {value}")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError(f"path escapes root: {value}")
    return resolved


def export_user_kit(root: Path, output: Path, manifest: Path | None = None) -> None:
    root = root.resolve()
    with output_transaction(root, output, ('build', 'dist'),
                            ('Makefile', 'macro.json.in', 'scripts/macro.py')) as output:
        _export_user_kit(root, output, manifest)


def _export_user_kit(root: Path, output: Path, manifest: Path | None) -> None:
    if manifest and manifest.resolve().is_relative_to(output):
        raise ValueError('output must not contain its export manifest')
    config = json.loads((manifest or root / 'scripts/config/user-kit.json').read_text())
    if set(config) != {'files', 'pages'}:
        raise ValueError('export manifest requires files and pages')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.kit-export-', dir=output.parent) as temp:
        staging = Path(temp) / 'kit'
        staging.mkdir()
        for name in config['files']:
            source = resolve_child(root / 'user-kit', name)
            target = resolve_child(staging, name)
            if not source.is_file() or source.is_symlink():
                raise ValueError(f'export entry must be a regular file: {name}')
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        if (root / 'LICENSE').is_file():
            shutil.copy2(root / 'LICENSE', staging / 'LICENSE')
        for locale in ('cn', 'en'):
            for page in config['pages']:
                source = resolve_child(root / 'user-kit/docs' / locale, page)
                target = resolve_child(staging / 'docs' / locale, page)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
        previous = output.with_name(output.name + '.previous')
        if previous.exists() or previous.is_symlink():
            raise ValueError(f'stale export backup requires inspection: {previous}')
        if output.exists():
            output.rename(previous)
        try:
            staging.rename(output)
        except BaseException:
            if previous.exists():
                previous.rename(output)
            raise
        shutil.rmtree(previous, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        export_user_kit(args.root, args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f'Exported standalone User Kit: {args.output}')


if __name__ == '__main__':
    main()
