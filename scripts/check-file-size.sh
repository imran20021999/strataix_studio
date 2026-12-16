#!/bin/sh
# Enforce the 600-line maximum for source files (see doc/coding-standards.md).
set -eu
cd "$(dirname "$0")/.."

MAX_LINES=600

find frontend/src frontend/shared backend \
  -type f \( -name '*.ts' -o -name '*.tsx' -o -name '*.py' -o -name '*.css' \) \
  -not -path '*/node_modules/*' \
  -not -path '*/.venv/*' \
  -not -path '*/__pycache__/*' \
  -print0 \
  | xargs -0 wc -l \
  | awk -v max="$MAX_LINES" '
      $2 != "total" && $1 > max {
        printf "File too long (%d > %d lines): %s\n", $1, max, $2
        bad = 1
      }
      END { if (bad) exit 1 }
    '

echo "File size check passed (<= $MAX_LINES lines)."
