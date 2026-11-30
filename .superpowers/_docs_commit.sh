#!/usr/bin/env bash
set -uo pipefail
git add docs/superpowers/plans/2026-11-25-eitaa-channel-crawl.md docs/superpowers/specs/2026-11-25-eitaa-channel-crawl-design.md
git commit -m "docs(eitaa): channel-crawl plan + design spec (T-02 amended against live fixture)"
echo "exit=$?"
