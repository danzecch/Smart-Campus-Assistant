# SPEC (filled by /intake, then the single source of truth. No code before INTAKE: DONE)

## Key times (needed for the reminders)
- Kickoff: [day time]
- Working skeleton deadline (about a quarter of the build): [kickoff + ~11h]
- Feature freeze (deadline minus 4h): [day time]
- Submission (deadline minus 30 min at the latest): [day time]
- Demo slot and length: [time, minutes]

## Challenge (paste the official text)
[paste here]

## Judging criteria -> proof in the demo
| Criterion | Weight | What the jury sees that proves it |
|---|---|---|
| [e.g. technical depth] | | |
| [e.g. use of sponsor technology] | | |
| [e.g. impact / business case] | | |
| [e.g. presentation] | | |

## Goal (one sentence)
[Specific person] has [problem]. Today they [workaround]. Our prototype [what it does].

## Demo script (3 minutes, one user flow, numbered)
1. Problem (about 30 s): the person, the pain, the current workaround
2. Trigger action: [what we do on stage]
3. Key moment: [the thing that makes them say wow, visible within about 90 s]
4. Before / after contrast: [numbers or a visible difference]
5. Closing impact line: [one sentence, memorable]

## What is real and what is simulated
| Part | Real or simulated | Note |
|---|---|---|
| The core feature the jury came to see | REAL, never mocked | |
| Slow or flaky inputs (API, data feed) | simulated is OK, declared | cached answers |

## Must-have (the demo fails without these)
- [ ] 

## Nice-to-have (only after every must-have passes, never after the freeze)
- [ ] 

## Interfaces between lanes (written BEFORE anyone codes against them)
[e.g. hardware writes JSON lines {t, value} to data/readings.jsonl, software reads it]

## Lanes
| Lane | Owner | Deliverable |
|---|---|---|
| Hardware | Person A | |
| Software (merge lead) | Person B | |
| Demo | Person A | |
| Pitch | Person B | |

Team of 2: each person owns 2 lanes, AI agents do most of the building. See docs/TEAM-OF-2.md.

## Tech choices (boring and known)
[language, framework, board, libraries, sponsor tools we must or want to use]

## Fallbacks
- Live demo fails: backup video + screenshots, keep talking
- Hardware fails: simulated input, said openly (core logic stays real)
- Wifi fails: phone hotspot, cached data

## Done checklist
- [ ] Demo script runs end to end with no help (`scripts/demo-check.sh`)
- [ ] `./tests/run_all.sh` passes
- [ ] Backup video recorded at freeze
- [ ] Pitch rehearsed 3 times out loud and timed, once with a stranger
- [ ] Submitted at least 30 minutes early
- [ ] `docs/reflection-report.md` filled in

## Contracts (interfaces between lanes)
Write every shared format here before anyone codes against it. See docs/COLLAB.md.
