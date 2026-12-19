#!/usr/bin/env bash
# Push this job's one commit to main, even if someone else pushed the same file while the job ran.
# Usage: bash scripts/save_push.sh      (called by update.yml after git commit)
# On a clash, files this job rebuilds from scratch keep this job's newer copy. Files that people or other jobs also edit
# (the page, the name list, the interview queue) keep the version already on main; the next hourly run adds its part again.
set -u
for i in 1 2 3 4 5; do
  if ! git pull -q --rebase --autostash; then
    for f in $(git diff --name-only --diff-filter=U); do
      case "$f" in
        index.html|scripts/*|data/admin.json|data/admin_queue.json|data/admin_ticker.json) side=--ours ;;   # in a rebase, "ours" is main
        *) side=--theirs ;;
      esac
      echo "clash on $f, keeping $side"; git checkout "$side" -- "$f" && git add -- "$f"
    done
    GIT_EDITOR=true git rebase --continue || { git rebase --abort; sleep $((i*7)); continue; }
  fi
  git push -q && exit 0
  sleep $((i*${WAIT:-7}))
done
exit 1
