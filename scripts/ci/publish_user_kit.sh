#!/usr/bin/env bash
# Synchronize an already-tested public artifact to its separate repository.
set -euo pipefail

fail() { printf 'error: %s\n' "$*" >&2; exit 1; }
[[ $# == 2 ]] || fail 'usage: publish_user_kit.sh EXPORT_DIR TARGET_CHECKOUT'
export_dir=$(realpath "$1")
target_dir=$(realpath "$2")
[[ "$export_dir" != "$target_dir" && "$export_dir" != "$target_dir/"* && "$target_dir" != "$export_dir/"* ]] || fail 'export and target directories must be separate'
[[ "${SOURCE_SHA:-}" =~ ^[0-9a-f]{40}$ ]] || fail 'SOURCE_SHA must be a full commit SHA'
[[ "${SOURCE_REPOSITORY:-}" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || fail 'SOURCE_REPOSITORY must be owner/repo'
[[ "${TARGET_REPOSITORY:-}" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || fail 'TARGET_REPOSITORY must be owner/repo'
[[ "${SOURCE_REPOSITORY,,}" != "${TARGET_REPOSITORY,,}" ]] || fail 'publication requires a separate repository'
for file in .gitignore Makefile README.md macro.json.in requirements.txt scripts/macro.py scripts/clean.py; do
  [[ -f "$export_dir/$file" ]] || fail "missing public export file: $file"
done
for item in .git .github build dist macro.json integration dev FrameTop.sv Makefile.dev; do
  [[ ! -e "$export_dir/$item" && ! -L "$export_dir/$item" ]] || fail "unexpected export entry: $item"
done
[[ -z "$(find "$export_dir" -type l -print -quit)" ]] || fail 'export must not contain symlinks'
[[ "$(git -C "$target_dir" rev-parse --show-toplevel)" == "$target_dir" ]] || fail 'target must be a repository root'
[[ "$(git -C "$target_dir" branch --show-current)" == main ]] || fail 'target checkout must be on main'
[[ -z "$(git -C "$target_dir" status --porcelain)" ]] || fail 'target checkout has uncommitted changes'
# The workflow checkout selects the configured remote. Refresh its main before
# making a normal child commit; a concurrent later update must fail the push.
git -C "$target_dir" fetch origin main
git -C "$target_dir" merge --ff-only origin/main
rsync -a --delete --exclude=.git "$export_dir/" "$target_dir/"
git -C "$target_dir" config user.name github-actions[bot]
git -C "$target_dir" config user.email 41898282+github-actions[bot]@users.noreply.github.com
git -C "$target_dir" add -A
if git -C "$target_dir" diff --cached --quiet; then
  printf 'User Kit unchanged; no publication commit needed.\n'
else
  git -C "$target_dir" commit -m "user-kit: export ${SOURCE_SHA}"
  git -C "$target_dir" push origin HEAD:main
fi
