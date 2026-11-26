---
description: Explore 3 different concepts in parallel, score them against the judging criteria, recommend one
---
Read SPEC.md (challenge, judging criteria, key times) and docs/open-questions.md.

Launch 3 subagents IN PARALLEL (one message, three Agent calls). Each takes a different angle:
- A "safest": the most reliable demo using the sponsor hardware or technology as intended.
- B "wow": the most impressive thing that can still be built before the skeleton deadline.
- C "different": an unusual use of AI, sensors or the business angle that other teams will not pick.

Each returns, in at most 12 lines: concept in one paragraph; the 3-minute demo in 5 steps; what is real vs simulated; biggest risk; effort per lane in hours; score 1-5 per judging criterion.

At the same time start background research for facts we need: `scripts/research.sh "<sponsor hardware datasheets and getting started>" "<similar past hackathon winners in this area>" "<best libraries and fastest path for concept B>"`.

Then compare in a table, recommend ONE (or a named hybrid) in at most 8 lines, and name the single biggest risk with its fallback. Wait for the human to choose. Log the choice and the rejected options in docs/open-questions.md.
