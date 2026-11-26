---
description: Simulate the jury in parallel (technical, sponsor, product) and list the highest value fixes
---
Read SPEC.md (judging criteria, demo script), PITCH.md and the current repo. Run `scripts/demo-check.sh` first.

Launch 3 subagents IN PARALLEL, each a different judge:
- Technical judge (deep engineer, distrusts claims)
- Sponsor engineer (checks that the sponsor technology is used well and with original code)
- Product / business judge (cares about the user, the pain and the impact)

Each: score every criterion 1-10 with one line of evidence, ask the 3 hardest questions, and name the top 3 fixes.

Then merge: the top 5 fixes ranked by (score gain / hours of work), the 10 likely questions with good short answers (write them to PITCH.md under "Likely questions"), and a verdict: "ready" or "not ready, because ...". Do not flatter. After the freeze only bug fixes and pitch changes are allowed.
