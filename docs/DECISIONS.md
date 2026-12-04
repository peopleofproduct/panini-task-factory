# Architecture Decision Records

Decisions are listed in the order they were made. Status: **accepted** unless
marked otherwise. Facts marked *(verified)* come from hand-checked observations
in the build brief and must not be "fixed" without new evidence.

## ADR-001: Pin zod at v4.5.4, not latest

- **Context:** zod v4.6.0 (7 Sep 2026) switched to the "Nub" package manager.
  At v4.6.7, `pnpm install --frozen-lockfile` fails with
  `ERR_PNPM_LOCKFILE_MISSING_DEPENDENCY`. The organizers' documented commands
  assume pnpm.
- **Decision:** base = commit `e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653`
  (tag `v4.5.4`) *(verified)* — the newest tag where the pnpm workflow works.
- **Consequence:** novelty must be checked against upstream `main`, not the
  base, or we'd pass off already-shipped features as new (e.g. `z.iban()`,
  `z.currencyCode()` — added in v4.6.x). That upstream check is a headline
  feature of the novelty gate.

## ADR-002: Shared verifier environment

- **Context:** `harbor task init` scaffolds `verifier.environment_mode =
  "separate"`, which runs tests in a different container that never sees the
  agent's code changes *(verified)*.
- **Decision:** set `environment_mode = "shared"` and delete
  `tests/Dockerfile`. Any verifier environment definition makes Harbor infer
  "separate".
- **Consequence:** the verifier runs inside the same container the agent
  modified; feature tests are copied in at verify time. The
  `shared-verifier` lint warning is suppressed inside the task itself via
  `[metadata.harbor.lint] ignore = ["shared-verifier"]` in task.toml —
  harbor 0.25 reads lint config from `metadata.harbor.lint`, so bare
  `harbor lint` stays clean without `--ignore` flags. (Separate mode was
  evaluated: the only agent→verifier channel is declared artifacts, which
  would force every task instruction to ask the agent to emit a diff
  artifact — a harness-contract leak into instruction.md.)

## ADR-003: Feature tests live only in `tests/`

- **Context:** Harbor lint rule `agent-image-test-leak` rejects tasks where
  test files are baked into the agent's image.
- **Decision:** `environment/` contains only runtime/build setup; all feature
  tests live in `tests/` and are copied into the repo at verify time.
- **Consequence:** the evaluated agent cannot see the grading tests; shared
  mode still works because tests are injected at verification.

## ADR-004: Gated fractional reward

- **Decision:** any non-passed pass_to_pass ID ⇒ reward 0.0; else reward =
  fraction of fail_to_pass IDs passing. Crashes/missing results ⇒ 0.0 written
  explicitly.
- **Rationale:** regression safety is a hard requirement — a partial
  implementation that breaks existing behaviour is worth zero regardless of
  how many feature tests pass.

## ADR-005: Dual verification (runtime + types) as the differentiator

- **Context:** zod's vitest setup runs `expectTypeOf` via tsc typecheck as
  part of `pnpm vitest run --project zod` *(verified)*.
- **Decision:** every feature test file must include runtime `expect`
  assertions *and* `expectTypeOf` assertions.
- **Consequence:** solutions that "run" but have wrong types fail — closer to
  how real TS libraries are judged. Type-assertion counts are surfaced in
  reports.

## ADR-006: Independent implementer and test-writer agents

- **Decision:** S6a (implementation) and S6b (test-gen) are separate LLM
  calls. S6b's prompt contains the spec plus existing test files *for style
  only* — structurally no access to `solution.patch`.
- **Rationale:** tests must verify the specification, not one implementation's
  quirks. Any correct solution should pass; incorrect ones should fail.
- **Verification:** the assembled S6b prompt is logged per run and auditable.

## ADR-007: Factory in Python 3.12; execution delegated to Harbor

- **Decision:** the pipeline (orchestration, gating, LLM calls, packaging,
  reporting) is Python; task running/grading is delegated to `harbor` +
  Docker.
- **Rationale:** keeps the factory portable (no Node toolchain requirement on
  the host) and ensures grading happens in the standard judge environment.

## ADR-008: Repo-specific logic behind a single adapter

- **Decision:** all zod specifics (install/build/test commands, test-ID
  format, result parsing, feature-test directory) live in
  `factory/adapters/zod.py` behind a `RepoAdapter` protocol.
- **Rationale:** demonstrates the pipeline is a reusable data engine, not a
  one-off script. We document extensibility but deliberately build no second
  adapter.

## ADR-009: Keep failures and manual fixes as first-class evidence

- **Decision:** rejected/failed candidates are archived under `failures/` with
  logs; any human intervention is recorded in `MANUAL_FIXES.md`.
- **Rationale:** transparency about failures is itself evidence of rigour;
  target is zero manual fixes.

## ADR-010: No vendored zod source

- **Decision:** zod is cloned at runtime inside Docker images at the pinned
  commit. The repo holds factory code, templates, patches, tests, evidence,
  docs — never zod's source tree.
- **Rationale:** licensing clarity (MIT notice still reproduced in
  THIRD_PARTY_NOTICES.md and each task.toml) and a small, reviewable repo.
