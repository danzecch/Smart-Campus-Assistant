#!/usr/bin/env bash
# Stand-in for the claude CLI to test the scripts without spending usage.
# FAKE_MODE: (default) round 1 fails, round 2 passes + DONE | stuck: always fails | human: asks for a human step
#            | fanout: adds one file, commits nothing | limit: prints a usage limit message | research: writes the research page
branch=$(git branch --show-current); lane=$(echo "$branch" | sed -E 's#^(lane|fan)/##; s#-[0-9]+$##')
mkdir -p docs/autopilot lanes/$lane
mode="${FAKE_MODE:-default}"
case "$mode" in
  fanout) echo "work $$ $(date +%N)" > lanes/$lane/out-$$.txt; echo "fake fanout $branch"; exit 0;;
  limit) echo "Claude usage limit reached"; exit 1;;
  human) printf '1. Plug in the board\n2. Report the serial output\n' > lanes/$lane/HUMAN-NEEDED.md; exit 0;;
  research) f=$(echo "$*" | grep -o 'docs/research/[a-z0-9-]*\.md' | head -1); mkdir -p docs/research; [ -n "$f" ] && echo "# fake research" > "$f"; exit 0;;
esac
n=docs/autopilot/.fake-count; c=$(( $(cat $n 2>/dev/null || echo 0) + 1 )); echo $c > $n
if [ "$mode" = stuck ]; then printf '#!/usr/bin/env bash\necho "SAME FAILURE"\nexit 1\n' > lanes/$lane/test.sh
elif [ $c -ge 2 ]; then printf '#!/usr/bin/env bash\necho ok\nexit 0\n' > lanes/$lane/test.sh; touch lanes/$lane/DONE
else printf '#!/usr/bin/env bash\necho "FAKE FAILURE"\nexit 1\n' > lanes/$lane/test.sh; fi
chmod +x lanes/$lane/test.sh; echo "fake round $c"
