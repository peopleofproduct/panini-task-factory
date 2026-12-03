# Pipeline Architecture

This document describes the architecture of Panini Task Factory: components,
data flow, the information barrier between authoring agents, and the adapter
boundary that keeps the design repo-agnostic.

## 1. Components

```
                    ┌──────────────────────────────────────────────┐
                    │                 factory (CLI)                │
                    │  `factory run --repo zod --n 5 --out tasks/` │
                    └──────────────────────┬───────────────────────┘
                                           │
                    ┌──────────────────────▼───────────────────────┐
                    │              Pipeline orchestrator           │
                    │        (sequential stages S1–S8, config)     │
                    └──┬────────┬────────┬────────┬───────┬────────┘
                       │        │        │        │       │
                ┌──────▼──┐ ┌───▼───┐ ┌──▼───┐ ┌──▼───┐ ┌─▼────────┐
                │Repo     │ │LLM    │ │Harbor│ │Git   │ │Evidence  │
                │adapter  │ │wrapper│ │runner│ │ops   │ │writer    │
                │(zod)    │ │       │ │      │ │      │ │          │
                └─────────┘ └───────┘ └──────┘ └──────┘ └──────────┘
```

- **Pipeline orchestrator** — runs stages S1–S8 in order, threads run state
  through `runs/<run-id>/`, and decides accept/reject/reserve per candidate.
- **Repo adapter** — the *only* place with zod-specific knowledge: clone URL,
  base commit, install/build/test commands, test-ID format, reward parsing.
- **LLM wrapper** — thin layer over Claude (API or headless `claude -p`).
  Logs every prompt and response verbatim to the run directory.
- **Harbor runner** — invokes `harbor lint`, `harbor check`, and
  `harbor run -a nop|oracle` against assembled task packages; parses
  `reward.txt` and logs.
- **Evidence writer** — promotes durable artefacts (logs, matrices, rejection
  reasons) into `evidence/` and `reports/`.

## 2. Directory structure (factory/)

```
factory/
├── cli.py                 # run / validate / report commands
├── config.yaml            # repo url, base_commit, versions, models, thresholds
├── stages/
│   ├── profile.py         # S1  clone → install → build → baseline test IDs
│   ├── ideate.py          # S2  LLM candidate generation grounded in API surface
│   ├── novelty.py         # S3  upstream diff + changelog + LLM judge gate
│   ├── diversity.py       # S4  axis assignment + similarity cap → top N
│   ├── spec.py            # S5  instruction.md authoring
│   ├── implement.py       # S6a reference solution agent (sees spec + repo)
│   ├── testgen.py         # S6b grading tests agent (sees spec ONLY)
│   ├── validate.py        # S7  lint → nop → oracle×3 → partial → repair ≤3
│   ├── mutate.py          # S7b mutation testing of solution-added lines
│   └── package.py         # S8  emit task folders + harbor check + report
├── adapters/
│   ├── base.py            # RepoAdapter interface
│   └── zod.py             # zod-specific implementation (S1 anchor)
├── llm/
│   ├── client.py          # API / claude -p dispatch
│   ├── prompts/           # prompt templates per stage
│   └── log.py             # prompt/response logging
├── templates/             # Dockerfile, test.sh, compute_reward, task.toml, instruction
├── runs/<run-id>/         # gitignored: stage JSON, LLM logs, harbor output
└── reports/               # summary.json + summary.md
```

## 3. Data flow per candidate

```
candidate idea (S2)
  ├─► novelty gate (S3)        ── reject ──► evidence/novelty_rejections.md
  ├─► diversity gate (S4)      ── demote ──► reserve/
  ├─► spec (S5)                ──► tasks/<id>/instruction.md
  ├─► implement (S6a)          ──► tasks/<id>/solution/solution.patch
  ├─► testgen   (S6b)          ──► tasks/<id>/tests/feature/*.test.ts
  │                               (prompt provably contains no patch)
  ├─► validate (S7)            ── nop 0.0 → oracle 1.0×3 → partial ∈ [0,1)
  │                            ── fail ──► repair ≤3 ── still fail ──► failures/
  ├─► mutate (S7b)             ── kill rate → reports/
  └─► package (S8)             ── harbor check → evidence/ + reports/summary.*
```

## 4. The information barrier (S6a vs S6b)

```
        ┌─────────────┐
        │ instruction │──────────────┐
        │     .md     │              │
        └─────────────┘              │
             │                       │
        ┌────▼─────────┐      ┌──────▼───────┐
        │ implementer  │      │ test-writer  │
        │ (S6a)        │      │ (S6b)        │
        │ sees: spec + │      │ sees: spec + │
        │ full repo    │      │ test STYLE   │
        │              │      │ ONLY         │
        └──────┬───────┘      └──────┬───────┘
               │                     │
        solution.patch        feature tests
               │                     │
               └────────► NO PATH ◄──┘
```

- The test-writer's prompt is assembled from the spec plus a few *existing*
  zod test files for style — never the patch or any file written by the
  implementer.
- Enforcement is structural: S6b runs in a separate call context; the code
  path that builds its prompt has no access to `solution.patch`. Each run's
  prompt log under `runs/<run-id>/` is auditable evidence.

## 5. Adapter boundary (extensibility)

`adapters/base.py` defines the repo-specific contract:

```python
class RepoAdapter(Protocol):
    repo_url: str
    base_commit: str
    def install_cmd(self) -> list[str]: ...
    def build_cmd(self) -> list[str]: ...
    def test_cmd(self, results_path: str) -> list[str]: ...
    def test_id_format(self, result: dict) -> str: ...
    def parse_results(self, path: str) -> dict[str, str]: ...  # id -> status
    def feature_test_dir(self) -> str: ...
```

Everything else — ideation, novelty, spec, implementation, validation,
reward logic, mutation, packaging — operates on the adapter interface and is
repo-agnostic. `docs/TECHNICAL.md` documents the "Extending to other
repositories" story; we intentionally do **not** build other adapters.

## 6. Validation matrix (per task)

| Check | Pass condition | Property proven |
|-------|----------------|-----------------|
| `harbor lint` | clean | package hygiene, no test leaks, no verifier installs |
| nop run | reward = 0.0 | feature absent at base; tests are fail-to-pass |
| oracle ×3 | reward = 1.0 each | reference solves it; grader stable |
| partial patch | 0.0 ≤ reward < 1.0 | partial credit works; grading discriminates |
| mutation | kill rate ≥ 80% | tests detect wrong code |

## 7. Configuration (`factory/config.yaml`)

```yaml
repo:
  url: https://github.com/colinhacks/zod
  base_commit: e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653
  base_tag: v4.5.4
  upstream_branch: main
env:
  node_version: "24"
  pnpm_version: "10.12.1"
models:
  ideate: claude-sonnet-4-5
  implement: claude-sonnet-4-5
  testgen: claude-sonnet-4-5
  judge: claude-sonnet-4-5
thresholds:
  oracle_runs: 3
  oracle_required: 1.0
  nop_required: 0.0
  mutation_target: 0.80
  mutation_floor: 0.60
  spec_similarity_max: 0.75
  repair_rounds_max: 3
```

Exact model IDs are pinned here once chosen and declared in README + TECHNICAL.
