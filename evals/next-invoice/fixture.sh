#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp -R "$here/files/." .
# An earlier payment was confirmed, so the supplier is already in the book.
cat > /tmp/before-you-pay-seed.$$ <<'JSON'
{"new": {"name": "Atlantico Filtros, S.A.", "country": "PT", "account": "PT50 0099 0012 0003 4567 8913 3",
         "bank_country": "PT", "sender": "faturas@atlanticofiltros.example"}}
JSON
python3 "$here/../../skills/check-payee/scripts/payee.py" remember /tmp/before-you-pay-seed.$$ --how "paid invoice FT 25/1822 to it and Helena confirmed it arrived"
rm /tmp/before-you-pay-seed.$$
