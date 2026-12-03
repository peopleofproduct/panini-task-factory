# Risk Register

Ordered by likelihood × impact. Mitigations are owned by pipeline stages or
milestones.

| # | Risk | Likelihood | Impact | Mitigation |
|---|------|-----------|--------|------------|
| R1 | LLM-generated reference patch doesn't build/pass | High | High | S7 repair loop (≤3 rounds) feeding compiler/test output back to implementer; discard to `failures/` if unfixable; generate extras |
| R2 | Oracle run flaky (non-deterministic reward) | Medium | High | Require oracle = 1.0 three consecutive times; mark flaky tasks; investigate root cause before shipping |
| R3 | Feature tests leak into agent image | Medium | High | `agent-image-test-leak` lint + structural rule: tests/ never copied into environment/ |
| R4 | Novel idea actually exists upstream | Medium | High | Three-layer S3 gate (grep main, changelog, LLM judge over v4.5.4..main diff); `z.iban()` regression test |
| R5 | Test-writer "sees" the solution via shared context | Low | High | Structural separation (separate call, no patch in prompt path); prompt logs audited per run |
| R6 | Harbor schema drift in 0.25.x | Medium | Medium | Validate task.toml against `harbor task schema`/`harbor lint` in M1; keep custom fields under `[metadata]` |
| R7 | Mutation kill rate below target | Medium | Medium | S7b feeds weak mutations back to testgen; accept ≥60% with documented justification if retries fail |
| R8 | Docker/env fragility on judge machine | Low | High | Pin node:24 image by digest, pnpm version, Python deps; verifier never installs; clean-room test in M5 |
| R9 | Timeline slip on automation (M2/M3) | Medium | High | Fallback: hand-built tasks count; keep ≥5 validated packages regardless of automation completeness |
| R10 | Type-level assertions too weak/flaky | Medium | Medium | M1 golden task verifies expectTypeOf enforcement end-to-end before scaling |
| R11 | Secrets accidentally committed | Low | High | .env gitignored, .env.example names-only, `gitleaks detect` before going public; revoke + disclose if found |
| R12 | Tasks too similar (diversity failure) | Medium | Medium | S4 axis-per-task rule + pairwise spec similarity threshold + distinct-files preference |

## Contingency triggers

- **End of Dec 4, M1 not passing:** stop all pipeline work; fix the golden
  task only — no task package = no submission.
- **End of Dec 5, <5 validated tasks:** prioritize validated task count over
  mutation polish; document partial mutation methodology instead.
- **Dec 6, 3 PM IST freeze:** only docs/video changes. Tag `submission-v1`,
  flip repo public, verify link logged-out.
