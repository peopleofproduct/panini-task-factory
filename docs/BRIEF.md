# Devin Build Brief: Panini Task Factory (Innodata AI Hackathon, Track 1)

**Product:** Panini Task Factory
**Repo:** `github.com/peopleofproduct/panini-task-factory`. Create it **private**. It becomes public only on Dec 6 (see section 10).
**Team:** People of Product™ / Panini Innovates©
**Hard deadline:** portal closes Sat 6 Dec 2026, 11:55 PM IST. Internal target: everything submitted by 6 PM IST, Dec 6.
**Read this whole brief before writing code.** The facts in sections 2 and 3 were verified by hand. Do not "fix" them.

---

## 0. What we are building, in plain words

AI labs need "exams" to measure whether coding AIs can actually build software. Each exam is a realistic assignment with a correct reference answer and an automatic grader. Writing these by hand is slow and expensive, and hand-made exams often leak into training data.

**Panini Task Factory writes these exams automatically.** Pointed at zod (a widely used TypeScript schema library) at a pinned commit, it runs these steps:

1. **Study:** learns the codebase and confirms its existing tests pass.
2. **Invent:** proposes realistic new features that do not exist yet.
3. **Prove novelty:** checks each idea against zod's latest upstream code and throws out anything already built.
4. **Specify:** writes a clear, developer-style instruction sheet.
5. **Build independently:** one agent writes the reference solution. A second agent writes the grading tests from the instruction sheet alone, never seeing the solution.
6. **Prove fairness:**
   - The untouched code must score 0%.
   - The reference solution must score 100%, three times in a row.
   - Deliberately broken solutions must be caught by the tests.
7. **Package & report:** emits Harbor-format task packages plus a full evidence trail.

The name comes from Pāṇini, whose grammar is a compact system of rules that generates valid language. Our factory reads a codebase's rules and generates valid tasks.

## 1. Goal

Build an **automated pipeline** (a "task factory"), not hand-written tasks. Given a local clone of `colinhacks/zod` at a pinned commit, the pipeline must continuously produce **feature-development task packages** in **Harbor v0.25.x** format. Each package must pass:

- `harbor run -p <task> -a nop -k 1 -o <out> --no-delete -y`, which must give **reward 0.0**: feature tests fail, regression tests pass.
- `harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y`, which must give **reward 1.0**.

The factory must output **at least 5 substantively different tasks**. They must differ in behaviour, rules or interactions, never just in wording. Tasks are **new features or behaviour changes only**: no bug fixes, no starting from a modified repo, and **no feature that already exists upstream** in zod's `main`.

**Judging, in priority order:**
1. **Implementation & repeatability.** Judges re-run everything in a standard Docker environment. Automated reliability beats manual fixes.
2. **Validity & validation evidence.** The nop/oracle matrix, test integrity, and mutation testing (strongly recommended).
3. **Task quality & novelty.** Realistic features, clear requirements, meaningful variation.

## 2. Fixed facts (verified, do not change)

| Item | Value |
|---|---|
| Repo | https://github.com/colinhacks/zod |
| Tag | `v4.5.4` (2026-08-29) |
| **base_commit** | `e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653` |
| Node | 24 (from `.nvmrc`) |
| Package manager | **pnpm 10.12.1** (pinned in package.json `packageManager`) |
| Install | `pnpm install --frozen-lockfile` (~14s) |
| Build | `pnpm build` (~14s) |
| Test | `pnpm vitest run --project zod`: 5,174 tests pass, ~56s, **includes type-level tests** (vitest typecheck with tsc) |
| Test files | `packages/zod/src/v4/classic/tests/*.test.ts` (89 files) plus others under `packages/zod/src` |
| Test ID format (`vitest list`) | `[zod] src/v4/classic/tests/coerce.test.ts > describe name > test name` |
| Machine-readable results | `--reporter=json --outputFile=results.json`, which gives `testResults[].assertionResults[].fullName` and `.status` |

> ⚠️ **Do NOT use v4.6.x or main as the base.** From v4.6.0 (7 Sep 2026) zod switched to the "Nub" package manager. At v4.6.7, `pnpm install --frozen-lockfile` **fails** with `ERR_PNPM_LOCKFILE_MISSING_DEPENDENCY`. v4.5.4 is the newest tag where the organizers' documented pnpm commands work.

> ⚠️ **Upstream novelty example:** `z.iban()` and `z.currencyCode()` do **not** exist at v4.5.4, but they **were added upstream** in v4.6.x. The factory must reject such ideas. The novelty gate checks zod `main`, not the base commit.

## 3. Harbor 0.25 facts (from reading the installed package source)

- Install: `pip install "harbor==0.25.*"` (we tested 0.25.0). Docker must be running.
- Scaffold reference: `harbor task init <org/name> --no-package` creates `instruction.md`, `task.toml` (`schema_version = "1.4"`), `environment/Dockerfile`, `solution/solve.sh`, `tests/test.sh`, and `tests/Dockerfile` + `tests/test_outputs.py`.
- **Verifier mode:** the scaffold sets `verifier.environment_mode = "separate"`. That runs tests in a *different container*, which would never see the agent's code changes. **Set `environment_mode = "shared"` and delete `tests/Dockerfile`.** A verifier environment definition makes Harbor infer "separate".
- At run time, Harbor copies `solution/` to `/solution` (oracle agent only) and `tests/` to `/tests` (verifier). The verifier writes **`/logs/verifier/reward.txt`**, a single float.
- Static checks to run on every task:
  - `harbor lint <task_dir>`. Rules include unpinned-image, unpinned-python-dependency, verifier-network-download, verifier-runtime-install, agent-image-test-leak.
  - `harbor check <task_dir>`. An LLM rubric review (default agent claude-code).
  - Save both outputs as evidence.
- **agent-image-test-leak:** feature tests must NOT be baked into `environment/` (the agent's image). They live only in `tests/` and are copied in at verify time.
- **verifier-runtime-install / verifier-network-download:** all test deps (vitest, typescript) must already be in the image. `test.sh` must not install or download anything.

## 4. Task package spec (every generated task)

```
tasks/<task-id>/
├── instruction.md          # ONLY file the evaluated agent sees. Full spec, no test code, no hints about test names.
├── task.toml
├── environment/
│   └── Dockerfile          # node:24 image pinned by digest; clone zod; checkout base_commit; pnpm i --frozen-lockfile; pnpm build
├── solution/
│   ├── solve.sh            # cd /app && git apply /solution/solution.patch && pnpm build
│   └── solution.patch      # reference implementation (source only, no tests)
└── tests/
    ├── test.sh             # copies feature test file(s) into repo, runs vitest with JSON reporter, computes reward
    ├── compute_reward.py   # (or .mjs) reward logic below
    ├── fail_to_pass.json   # list of new feature test IDs
    ├── pass_to_pass.json   # list of existing regression test IDs (full zod project suite at base)
    └── feature/<name>.test.ts
```

**task.toml (minimum):**
```toml
schema_version = "1.4"

[metadata]
repo = "colinhacks/zod"
repo_url = "https://github.com/colinhacks/zod"
base_commit = "e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653"
base_tag = "v4.5.4"
license = "MIT"
task_type = "feature"
variation_axis = "<one of the axes in section 6>"
generator = "panini-task-factory <version>"

[verifier]
timeout_sec = 900.0
environment_mode = "shared"

[agent]
timeout_sec = 1800.0

[environment]
build_timeout_sec = 1200.0
```
Validate the TOML against `harbor task schema` / `harbor lint`. If a field name differs in 0.25.0, follow the schema and keep the custom fields under `[metadata]`.

**Reward logic (test.sh → compute_reward):**
1. Copy `/tests/feature/*.test.ts` into `packages/zod/src/v4/classic/tests/` (or the module's own test folder).
2. Run `pnpm vitest run --project zod --reporter=json --outputFile=/logs/verifier/results.json`. Do not abort on failure.
3. Map results to IDs using the same format as the JSON lists.
4. **If any pass_to_pass ID is not "passed", reward = 0.0.**
5. Otherwise reward = (fail_to_pass passed) / (fail_to_pass total).
6. Write the reward to `/logs/verifier/reward.txt`. Also write a CTRF/summary JSON for logs.
7. A missing results file or a crash must still write `0.0` and a clear error, so a run never crashes and returns null.

**Type-level tests are our differentiator.** Every feature test file should include both:
- runtime assertions (`expect(...)`), and
- type assertions (`expectTypeOf(...)`), which zod's vitest typecheck already enforces.

A solution that works at runtime but has wrong TypeScript types must fail. This "dual verification" is our headline in the deck.

## 5. Pipeline architecture (Python 3.12, CLI: `factory`)

```
factory/
├── cli.py                 # `factory run --repo zod --n 5 --out tasks/`, `factory validate tasks/`, `factory report`
├── config.yaml            # repo url, base_commit, node/pnpm versions, model names, thresholds
├── stages/
│   ├── profile.py         # S1
│   ├── ideate.py          # S2
│   ├── novelty.py         # S3
│   ├── diversity.py       # S4
│   ├── spec.py            # S5
│   ├── implement.py       # S6a
│   ├── testgen.py         # S6b
│   ├── validate.py        # S7
│   ├── mutate.py          # S7b
│   └── package.py         # S8
├── llm/                   # thin wrapper; Claude via API or Claude Code headless (`claude -p`); log every prompt/response
├── templates/             # Dockerfile, test.sh, compute_reward, task.toml, instruction.md skeleton
├── runs/<run-id>/         # all logs, per-stage JSON, harbor outputs
└── reports/               # summary.json + summary.md (+ optional HTML)
```

**S1 Profile.**
- Clone, checkout base_commit, assert `git rev-parse HEAD` equals base_commit.
- Install, build, then run the full suite with the JSON reporter. Store every passing test ID; this becomes `pass_to_pass` (exclude skipped).
- Extract the public API surface: exports of `packages/zod/src/v4/classic/schemas.ts`, `core/api.ts`, `core/checks.ts`. Map each module to its test files.

**S2 Ideate.**
- The LLM proposes ~15 candidates grounded in the API surface. Each one carries: an axis, a title, behaviour rules, public API signature, examples, and edge cases.

**S3 Novelty gate.** Reject a candidate if the feature exists upstream:
- fetch zod `main` (shallow) and grep for proposed identifiers;
- check upstream `CHANGELOG`/release notes;
- run an LLM judge comparing the idea against the upstream diff `v4.5.4..main` for the touched files.

Log every rejection with its reason. The IBAN case is our regression test for this gate.

**S4 Diversity gate.**
- At most one task per axis.
- Pairwise semantic similarity of the specs must stay under a threshold.
- Different files touched where possible.
- Pick the top 5 (factory may produce extras, kept as "reserve").

**S5 Spec.**
- Write `instruction.md`: context, exact API signature and types, behaviour rules, error messages/issue codes, examples, and non-goals.
- No test names, no implementation hints beyond the public contract.

**S6a Implement and S6b Test-gen.** These are independent agents:
- The implementer sees the spec plus the repo and outputs `solution.patch` (source only).
- The test-writer sees **only the spec** plus existing test style, and outputs feature tests (runtime + `expectTypeOf`).
- Never let the test-writer see the patch.

**S7 Validate.** For each candidate:
1. Build the package and run `harbor lint`.
2. Run Harbor **nop**, which must give 0.0. If a feature test passes on nop, the test is wrong (not fail-to-pass); drop or fix that test.
3. Run Harbor **oracle** 3×. It must give 1.0 every time; otherwise mark the task flaky.
4. Run a **partial check**: apply half the patch hunks where possible and expect a reward strictly between 0 and 1, or 0. Log the result.
5. On failure, run a repair loop of at most 3 rounds, feeding the failure logs back to the right agent (implementer or test-writer). Still failing means discard, but keep it in `failures/` with logs. Judges want failure cases.

**S7b Mutation testing.**
- Mutate lines **added by solution.patch**: flip comparators, swap boolean ops, off-by-one on numeric literals, drop a check, return early.
- Rebuild and run only the feature tests. Report the kill rate per task; target ≥80%.
- If it falls below 60%, send it back to test-gen for stronger tests.

**S8 Package & report.**
- Write the final task folders and run `harbor check` on each.
- `reports/summary.md` covers, per task: axis, files touched, nop reward, oracle rewards ×3, mutation kill %, lint/check results, and runtime.
- Plus aggregate metrics: candidates proposed, rejected per gate, repair rounds, total time and tokens.

**Optional S9, if time allows: difficulty calibration.**
- Run a real agent on each task via Harbor (e.g. `-a claude-code` with a smaller model, k=3) and record its solve rate.
- This shows tasks are discriminative.
- Note: this uses event API credits, and it's a stretch goal only.

## 6. Variation axes for zod (one task per axis)

1. **New string format with a checksum.** India fintech identifiers (our brand angle). Example: `z.gstin()` with mod-36 check character, `z.ifsc()`, or `z.upi()` VPA. Must include issue codes and JSON Schema output.
2. **Numeric/money semantics.** Example: `.maxDecimals(n)` / `.scale(n)` on numbers, or a `z.decimalString()` with precision/scale.
3. **Object/collection behaviour.** Example: key renaming with correct output types, or conditional-required fields.
4. **Error and issue reporting.** Example: a parse option that limits or aggregates issues, or new issue metadata.
5. **Composition/union semantics.** Example: a discriminated union with a fallback branch, or schema-level defaults interacting with optional/nullable.
6. **JSON Schema / metadata output.** Example: a new `toJSONSchema` option, or support for a new construct.

These are **seeds only**. Every idea must still pass S3 against `main`. If one is upstream, the factory picks another; it does not hand-edit.

## 7. Deliverables (the factory repo must contain all of these)

1. **Runnable source.** A clean public repo under `github.com/peopleofproduct`. The README has one-command setup (`make setup`, `make factory`, `make validate`) and lists prerequisites (Docker, Python 3.12, harbor 0.25.x, API key env var names).
2. **Sample outputs.** `tasks/` holds ≥5 validated packages, each tagged with base_commit, plus `reserve/` and `failures/`.
3. **Validation evidence.** `evidence/` holds Harbor nop/oracle logs per task, lint/check output, mutation reports, `summary.md`, failure cases and every manual fix. Aim for zero manual fixes; any you do make, log in `MANUAL_FIXES.md`.
4. **Technical explanation.** `docs/TECHNICAL.md` covers architecture, design decisions, assumptions (why v4.5.4, the Nub trap, shared verifier), reused components, **all models and tools declared** (Devin, Claude/Claude Code, any others), the variation strategy and limitations.
5. **Demo video**, 3–5 minutes:
   - `make factory` running live (sped up if needed);
   - a gate rejecting an upstream idea (IBAN);
   - nop = 0.0 and oracle = 1.0;
   - a mutation report;
   - one task's instruction.md alongside its tests.

## 8. Build order (milestones; do not skip M1)

- **M1, tonight (Dec 3–4): one hand-built "golden" task.** It must pass `harbor lint`, nop = 0.0 and oracle = 1.0 locally. This locks the Dockerfile, test.sh, reward logic and ID format. Everything else templates from it.
- **M2 (Dec 4):** S1, S5, S6, S7 automated end to end for one idea. Commit it.
- **M3 (Dec 4–5):** S2, S3, S4 plus the repair loop. Run the factory for ≥8 candidates and keep the best 5.
- **M4 (Dec 5):** mutation testing, harbor check, reports, failure-case capture.
- **M5 (Dec 5–6):** docs, README clean-room test, demo video.
  - Clean-room test: fresh clone, run the README commands on a fresh machine or container exactly as a judge would.
- **Freeze at 3 PM IST, Dec 6.** After that, only docs and video.

## 9. Design principles: our strengths (build them in AND document them)

These principles are what make this factory strong. Every one must be **implemented**, **visible in the output**, and **explained in README.md and docs/TECHNICAL.md**.

**Tone rule for all docs, the README and the demo script.** Describe what *we* do and *why it matters*. Never compare against other teams or tools, never use words like "unlike others" or "better than", and never make claims we cannot back with evidence in `evidence/`. Let the evidence do the persuading. Mentioning published prior work (SWE-bench, SWE-smith, FEA-Bench) is fine as *context*: say what gap the research points to, not who is worse.

1. **Dual verification: behaviour and types.**
   - What: every task's tests assert runtime behaviour (`expect`) and TypeScript types (`expectTypeOf`, enforced by zod's vitest typecheck).
   - Why it matters: a solution that "runs" but ships wrong types fails, which is how real TypeScript libraries are judged. This makes tasks harder to game and closer to production standards.
   - Show it: a per-task "type assertions: N" count in the report, and one demo shot of a type-only failure.

2. **Provable novelty.**
   - What: an upstream gate checks each idea against zod `main`, not just the base commit, and logs every rejection with its reason.
   - Why it matters: guarantees that tasks are genuinely new work and that the reference answers don't exist anywhere upstream.
   - Show it: `evidence/novelty_rejections.md`, with `z.iban()` / `z.currencyCode()` as the documented example of the gate working.

3. **Independent test authorship.**
   - What: the test-writer agent sees only the instruction sheet, never the reference solution.
   - Why it matters: tests check the *specification*, not one implementation's quirks, so any correct solution passes and incorrect ones fail.
   - Show it: the TECHNICAL.md architecture diagram makes this information barrier explicit, and the run logs prove it (the test-gen prompt contains no patch).

4. **Fairness proven on every task.**
   - What: each task gets:
     - Harbor nop = 0.0;
     - Harbor oracle = 1.0, three times (flakiness check);
     - a partial-solution check;
     - mutation testing on the solution's added lines, with a kill rate reported per task.
   - Why it matters: each of these proves a different property: the feature is absent, the reference works, the grader is stable, and the tests actually detect wrong code.
   - Show it: a validation matrix table in `reports/summary.md` (one row per task, one column per check).

5. **Substantive variation by design.**
   - What: each task is assigned a distinct axis (string formats with checksums, numeric/money semantics, object behaviour, error reporting, composition, JSON Schema output), plus a similarity check between specs.
   - Why it matters: the five tasks exercise different parts of the library and different engineering skills, not reworded copies.
   - Show it: a variation table in TECHNICAL.md listing axis, files touched, and the skills exercised per task.

6. **Real-world feature realism.**
   - What: features are chosen to resemble requests a library maintainer would actually receive. One axis targets real Indian fintech identifiers (GSTIN, IFSC, UPI VPA) with genuine checksum or format rules.
   - Why it matters: realistic tasks measure realistic engineering. Region-specific formats test whether a model can implement a precise external specification, not just recall common patterns.
   - Show it: each instruction.md reads like a real maintainer issue/ticket.

7. **Honest, reproducible engineering.**
   - What:
     - a pinned base commit (v4.5.4, with the reason documented: newer tags switched to Nub, which breaks the documented pnpm workflow);
     - pinned images and dependencies;
     - one-command setup;
     - a clean-room run;
     - failure cases kept in `failures/`;
     - manual fixes logged in `MANUAL_FIXES.md` (target: zero).
   - Why it matters: anyone can re-run the factory and get the same verdicts. Transparency about failures is itself evidence of rigour.
   - Show it: the README "Reproduce in 3 commands" section, plus run metrics (time, tokens, candidates → accepted funnel).

8. **Built to scale beyond one repo (state it, don't build it).**
   - What: TECHNICAL.md has a short "Extending to other repositories" section. Repo-specific logic lives in one adapter (install, build, test-ID format, reward parsing); everything else is repo-agnostic.
   - Why it matters: it shows the design is a reusable data engine, not a one-off script.
   - Scope note: do NOT spend time implementing other adapters. Keep the adapter boundary clean in code and describe it in docs.

**Positioning line** for the README header, the deck and the video intro (use verbatim):
> *Panini Task Factory automatically generates realistic, never-before-built TypeScript feature tasks for evaluating coding AI. Every task is graded on behaviour and types, and every task ships with its own proof of validity.*

**Research context paragraph** for TECHNICAL.md, adapted as needed:
> Benchmarks such as SWE-bench established the fail-to-pass / pass-to-pass format for evaluating coding agents on real repositories. Synthetic pipelines like SWE-smith showed that task creation can be automated at scale by injecting bugs. Research on feature implementation (FEA-Bench, ACL 2025) found that language models perform significantly worse when building new features than when fixing existing code. Panini Task Factory focuses on that harder, less-covered category: it synthesises brand-new feature work, in TypeScript, with automated proof that each task is novel, solvable, and strictly graded.

## 10. Repository, licence & release

- **Name and access:** `peopleofproduct/panini-task-factory`. Keep it **private** while building.
- **Licence:** AGPL-3.0 for our code. Include zod's MIT notice in `THIRD_PARTY_NOTICES.md` and in each task's `task.toml` license field, because reference patches modify zod source (task packages stay MIT — they are zod-derived).
- **Do not vendor zod's source.** The pipeline clones it at the pinned commit at run time. The repo holds only factory code, templates, generated task packages (patches + tests), evidence, docs and reports.
- **Secrets:**
  - API keys only via environment variables;
  - `.env` and `runs/` scratch data in `.gitignore`, with a `.env.example` listing the variable names only;
  - before going public, scan the full git history for secrets (e.g. `gitleaks detect`). If any key was ever committed, tell the team so it can be revoked. Do not just delete it.
- **README structure:**
  1. positioning line;
  2. what it does (the 7 steps from section 0);
  3. Reproduce in 3 commands;
  4. prerequisites;
  5. outputs;
  6. validation matrix summary;
  7. demo video link;
  8. models and tools declared;
  9. licence.
- **Release on Dec 6:**
  1. Run the clean-room test.
  2. Tag `submission-v1`.
  3. Make the repo public.
  4. Verify the link in a logged-out/incognito browser.
  5. Hand the link to the team for the portal.
- **After submission:** no breaking changes on `main` until judging ends (finale Dec 20).

## 11. Rules to respect

- **No tests that need network or real credentials.** No vulnerability/exploit tasks. Security-flavoured *features* (validators) are fine.
- **Generated features must not exist upstream.**
- **Keep API keys in env vars only.** Never commit them; add `.env` to `.gitignore`.
- **Pin everything:** the node image digest, pnpm version, Python deps (`requirements.txt` with versions), and harbor `0.25.*`.
