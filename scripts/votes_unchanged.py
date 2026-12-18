"""Exit 0 when this vote check found nothing new and the last save is under 18 minutes old (so there is nothing to save yet)."""
import json, subprocess, sys
from datetime import datetime, timezone


def head(f):
    return json.loads(subprocess.run(['git', 'show', 'HEAD:' + f], capture_output=True, text=True, check=True).stdout)


try:
    old, new = head('data/tally.json'), json.load(open('data/tally.json'))
    same = all(old.get(k) == new.get(k) for k in ('newest', 'rolls'))
    last = datetime.fromisoformat(head('data/congress.json')['exported'].replace('Z', '+00:00'))
    sys.exit(0 if same and (datetime.now(timezone.utc) - last).total_seconds() < 18 * 60 else 1)
except SystemExit:
    raise
except Exception as e:
    print('compare failed, saving:', e); sys.exit(1)
