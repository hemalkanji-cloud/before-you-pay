#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp -R "$here/files/." .
if [ -e "$HOME/.before-you-pay" ]; then
  echo "This HOME already has a supplier book. Run the case through claude plugin eval, which uses an empty one." >&2
  exit 1
fi
# An earlier payment was confirmed, so the supplier is already in the book.
cat > /tmp/before-you-pay-seed.$$ <<'JSON'
{"new": {"name": "Atlantico Filtros, S.A.", "country": "PT", "account": "PT50 0099 0012 0003 4567 8913 3",
         "bank_country": "PT", "sender": "faturas@atlanticofiltros.example"}}
JSON
python3 "$here/../../skills/check-payee/scripts/payee.py" remember /tmp/before-you-pay-seed.$$ --how "paid invoice FT 25/1822 to it and Helena confirmed it arrived"
rm /tmp/before-you-pay-seed.$$
