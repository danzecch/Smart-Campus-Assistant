#!/usr/bin/env bash
# Parallel web research, up to 3 topics at once. Each topic becomes docs/research/<slug>.md (max 1 page, with source links).
# Usage: scripts/research.sh "topic one" "topic two" "topic three"
set -u
cd "$(dirname "$0")/.." || exit 1
CLAUDE_BIN="${CLAUDE_BIN:-claude}"
[ $# -ge 1 ] || { echo 'usage: scripts/research.sh "topic" ["topic" ...]'; exit 1; }
command -v "$CLAUDE_BIN" >/dev/null || { echo "claude CLI not found"; exit 1; }
mkdir -p docs/research
n=0
for topic in "$@"; do
  slug=$(printf %s "$topic" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9' '-' | cut -c1-40)
  out="docs/research/$slug.md"
  (
    "$CLAUDE_BIN" -p "Research this for our hackathon team: $topic
Context: read SPEC.md if it exists. Use web search. Prefer official docs, datasheets and getting-started guides over blogs.
Write ONE page to $out with: the 5 facts we need most, what we can reuse (links, libraries, example code), the 3 biggest risks, and a recommended next step. Every claim gets a source URL. No long quotes. If something is unknown say so." \
      --permission-mode acceptEdits --max-turns 30 \
      --allowedTools "WebSearch" "WebFetch" "Read" "Write" > "docs/research/$slug.log" 2>&1
    echo "done: $out"
  ) &
  n=$((n+1)); [ $((n % 3)) -eq 0 ] && wait
done
wait
echo "Research finished. Read docs/research/*.md"
