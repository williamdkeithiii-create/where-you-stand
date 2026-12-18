"""Exit 0 when this ticker check found nothing new and the last save is under 55 minutes old (so there is nothing to save yet)."""
import json, subprocess, sys
from datetime import datetime, timezone

F = 'data/admin_ticker.json'
try:
    old = json.loads(subprocess.run(['git', 'show', 'HEAD:' + F], capture_output=True, text=True, check=True).stdout)
    new = json.load(open(F))
    same = all(old.get(k) == new.get(k) for k in ('president', 'new_administration', 'items', 'events'))
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(old['updated'].replace('Z', '+00:00'))).total_seconds()
    sys.exit(0 if same and age < 55 * 60 else 1)
except SystemExit:
    raise
except Exception as e:
    print('compare failed, saving:', e); sys.exit(1)
