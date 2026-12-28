#!/usr/bin/env bash
# Create safe, random local secrets once. Do not replace an existing .env.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 - <<'PYCODE'
from pathlib import Path
from secrets import token_hex

# Keep existing non-empty values and fill missing or empty settings.
file = Path('.env')
existing = file.read_text(encoding='utf-8') if file.exists() else ''
new_values = {
    'POSTGRES_PASSWORD': token_hex(24),
    'ACCESS_TOKEN_TTL_MINUTES': '60',
    'LOG_LEVEL': 'INFO',
}
lines = existing.splitlines()
positions = {
    line.split('=', 1)[0].strip(): index
    for index, line in enumerate(lines)
    if '=' in line and not line.lstrip().startswith('#')
}
changed = False
for key, default in new_values.items():
    position = positions.get(key)
    if position is None:
        lines.append(f'{key}={default}')
        changed = True
    elif not lines[position].split('=', 1)[1].strip():
        lines[position] = f'{key}={default}'
        changed = True

if changed:
    if not existing:
        lines.insert(0, '# Local development secrets. Never commit this file.')
    file.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    file.chmod(0o600)
    print('Filled missing local settings in .env. Existing values were kept.')
else:
    print('Local .env already has the required keys. Nothing was changed.')
PYCODE
