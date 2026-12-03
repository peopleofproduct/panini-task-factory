# Timeline & Milestones

Hard deadline: hackathon portal closes **Sat 6 Dec 2026, 11:55 PM IST**.
Internal target: everything submitted by **6 PM IST, Dec 6**.
**Freeze: 3 PM IST, Dec 6** — after that, docs and video only.

| When | Milestone | Deliverable |
|------|-----------|-------------|
| Dec 3–4 (night) | **M1 — Golden task** | One hand-built task package passing `harbor lint`, nop = 0.0, oracle = 1.0 locally. Locks Dockerfile, test.sh, reward logic, test-ID format. Everything else templates from it. |
| Dec 4 | **M2 — Core pipeline** | S1 (profile), S5 (spec), S6 (implement + testgen), S7 (validate) automated end-to-end for one idea. Committed. |
| Dec 4–5 | **M3 — Discovery & gates** | S2 (ideate), S3 (novelty), S4 (diversity) + repair loop. Run factory for ≥8 candidates; keep best 5 (+reserve). |
| Dec 5 | **M4 — Evidence & mutation** | S7b mutation testing, `harbor check`, `reports/summary.md`, failure-case capture in `failures/`. |
| Dec 5–6 | **M5 — Ship** | TECHNICAL.md, README final, clean-room test (fresh clone, judge-style run), demo video (3–5 min), tag `submission-v1`. |
| Dec 6, ≤3 PM IST | **Freeze** | Repo goes public, link verified logged-out, handed to team for portal. |
| Dec 20 | Judging finale | No breaking changes on `main` until then. |

## Demo video shot list (3–5 min)

1. `make factory` running live (sped up if needed)
2. A gate rejecting an upstream idea (`z.iban()` regression case)
3. nop = 0.0 and oracle = 1.0 on a task
4. A mutation report (kill rate)
5. One task's `instruction.md` alongside its tests

## Daily risk checkpoints

- **End of Dec 4:** if M1/M2 slip, descope to hand-built tasks + partial
  automation rather than risking zero validated tasks.
- **End of Dec 5:** if mutation testing isn't automatable in time, run a
  reduced mutation set manually and document methodology in TECHNICAL.md.
