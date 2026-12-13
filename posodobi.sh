#!/usr/bin/env bash
# Zajame sveže podatke z Infoneve in jih pošlje na GitHub (veja main).
# Uporaba (v Termuxu):  ./posodobi.sh          ali  ./posodobi.sh --debug
set -euo pipefail
cd "$(dirname "$0")"

echo "==> Prenašam najnovejšo različico z GitHuba ..."
git pull --rebase --autostash -q origin main

echo "==> Zajemam podatke z Infoneve ..."
python scripts/fetch_infoneve.py -o data.json "$@"

git add data.json
if git diff --cached --quiet; then
  echo "==> Ni sprememb, ni kaj poslati."
  exit 0
fi

echo "==> Pošiljam data.json na GitHub ..."
git commit -q -m "chore: posodobi Infoneve data.json ($(date -u +'%Y-%m-%d %H:%M UTC'), telefon)"
git push -q origin HEAD:main
echo "==> Končano. Stran se bo osvežila v 1–2 minutah."
