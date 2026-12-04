"""S7b Mutation testing — prove the feature tests detect wrong code.

Mutations are applied ONLY to lines added by solution.patch:

  - comparator flip   (< <= > >= === !== == !=)
  - boolean swap      (&& <-> ||)
  - off-by-one        (numeric literal n -> n+1)
  - boolean literal   (true <-> false)
  - drop-a-statement  (delete a `return`/`if`-leading added line)

vitest resolves zod to source via the @zod/source export condition, so a
mutant is evaluated with NO rebuild: apply patch once in the env image,
swap in each mutated file, run only the feature test file. A mutant is
"killed" when any feature test fails (runtime or typecheck).

Kill rate = killed / total. >= mutation_target is the goal;
< mutation_floor sends the task back to test-gen for stronger tests.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..adapters import RepoAdapter
from ..config import Config
from ..images import docker, image_tag
from ..runctx import RunCtx

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_COMPARATOR = re.compile(r"(===|!==|==|!=|<=|>=|<|>)")
_NUMBER = re.compile(r"(?<![\w.])(-?\d+)(?![\w.]*/)")


def _mutations_for_line(src: str) -> list[tuple[str, str]]:
    """Return (rule, mutated-line) pairs for one added source line."""
    out: list[tuple[str, str]] = []

    def flip(m: re.Match) -> str:
        table = {"===": "!==", "!==": "===", "==": "!=", "!=": "==",
                 "<=": ">", ">=": "<", "<": ">=", ">": "<="}
        return table[m.group(1)]

    mut = _COMPARATOR.sub(flip, src, count=1)
    if mut != src:
        out.append(("comparator-flip", mut))
    if "&&" in src:
        out.append(("bool-swap", src.replace("&&", "||", 1)))
    elif "||" in src:
        out.append(("bool-swap", src.replace("||", "&&", 1)))
    for m in _NUMBER.finditer(src):
        n = m.group(1)
        if n.lstrip("-").isdigit() and abs(int(n)) < 10_000:
            out.append(("off-by-one", src[: m.start()] + str(int(n) + 1) + src[m.end():]))
            break
    if "true" in src:
        out.append(("bool-literal", src.replace("true", "false", 1)))
    elif "false" in src:
        out.append(("bool-literal", src.replace("false", "true", 1)))
    if re.match(r"\s*(return|if\b)", src):
        out.append(("drop-statement", "// mutated: statement dropped\n"))
    return out


@dataclass
class Mutant:
    file: str
    line_no: int
    rule: str
    original: str
    mutated: str
    killed: bool | None = None


def parse_added_lines(patch: Path) -> dict[str, list[tuple[int, str]]]:
    """Map each touched file -> [(new-file line no, added source line)]."""
    added: dict[str, list[tuple[int, str]]] = {}
    cur_file = None
    lineno = 0
    for line in patch.read_text().splitlines():
        if line.startswith("+++ b/"):
            cur_file = line[6:]
            continue
        m = _HUNK.match(line)
        if m:
            lineno = int(m.group(1))
            continue
        if cur_file is None:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            added.setdefault(cur_file, []).append((lineno, line[1:] + "\n"))
            lineno += 1
        elif line.startswith("-"):
            continue
        else:
            lineno += 1
    return added


_COMMENT = re.compile(r"^\s*(//|/\*|\*)")


def generate_mutants(patch: Path, max_mutants: int = 12) -> list[Mutant]:
    mutants: list[Mutant] = []
    for file, lines in parse_added_lines(patch).items():
        for lineno, src in lines:
            # Skip comment/docstring/blank lines: mutating them creates
            # equivalent mutants that can never be killed and distort the rate.
            if not src.strip() or _COMMENT.match(src):
                continue
            for rule, mutated in _mutations_for_line(src):
                mutants.append(Mutant(file, lineno, rule, src, mutated))
                if len(mutants) >= max_mutants:
                    return mutants
    return mutants


def _apply_line(content: str, lineno: int, new: str) -> str:
    parts = content.splitlines(keepends=True)
    if 1 <= lineno <= len(parts):
        parts[lineno - 1] = new if new.endswith("\n") else new + "\n"
    return "".join(parts)


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    cfg: Config,
    task_dir: Path,
    candidate: dict[str, Any],
    max_mutants: int = 12,
) -> dict[str, Any]:
    """Mutate the task's solution patch; return kill stats."""
    t0 = time.time()
    task_id = candidate["id"]
    stage = ctx.stage_dir(f"mutate-{task_id}")
    patch = task_dir / "solution" / "solution.patch"
    feat_dir = task_dir / "tests" / "feature"
    feature_files = sorted(feat_dir.glob("*.test.ts"))

    mutants = generate_mutants(patch, max_mutants=max_mutants)
    if not mutants:
        ctx.log("S7b", f"{task_id}: no mutatable lines in patch")
        result = {"task_id": task_id, "kill_rate": None, "mutants": [], "status": "no-mutants"}
        ctx.write_stage(f"mutate-{task_id}", result)
        return result

    image = image_tag(adapter)
    name = f"panini-mutate-{task_id}-{int(t0)}"
    docker("run", "-d", "--name", name, image, "sleep", str(120 * len(mutants) + 600))

    killed = 0
    try:
        docker("cp", str(patch), f"{name}:/tmp/solution.patch")
        docker("exec", name, "bash", "-c",
               f"cd {adapter.workdir()} && git apply /tmp/solution.patch")

        # copy the feature tests in once
        for tf in feature_files:
            docker("cp", str(tf), f"{name}:{adapter.workdir()}/{adapter.feature_test_dir()}/{tf.name}")
        test_args = " ".join(
            f"{adapter.feature_test_dir()}/{tf.name}" for tf in feature_files
        )

        # snapshot the pristine patched files we will mutate
        touched = sorted({m.file for m in mutants})
        pristine: dict[str, Path] = {}
        for rel in touched:
            local = stage / "pristine" / rel
            local.parent.mkdir(parents=True, exist_ok=True)
            docker("cp", f"{name}:{adapter.workdir()}/{rel}", str(local))
            pristine[rel] = local

        # wait — docker cp of a file into `local` treats local as the file path
        for m in mutants:
            src_file = pristine[m.file]
            content = src_file.read_text()
            mutated = _apply_line(content, m.line_no, m.mutated)
            mut_path = stage / "mut.ts"
            mut_path.write_text(mutated)
            docker("cp", str(mut_path), f"{name}:{adapter.workdir()}/{m.file}")
            p = docker(
                "exec", name, "bash", "-c",
                f"cd {adapter.workdir()} && pnpm vitest run --project zod {test_args} >/tmp/mut.log 2>&1; echo EXIT=$?; tail -3 /tmp/mut.log",
                check=False,
            )
            m.killed = "EXIT=0" not in p.stdout
            killed += bool(m.killed)
            # restore
            docker("cp", str(src_file), f"{name}:{adapter.workdir()}/{m.file}")
            ctx.log("S7b", f"{task_id}: mutant {m.rule}@{m.file}:{m.line_no} "
                    f"{'killed' if m.killed else 'SURVIVED'}")
    finally:
        docker("rm", "-f", name, check=False)

    kill_rate = killed / len(mutants)
    status = "pass" if kill_rate >= cfg.thresholds.mutation_target else (
        "weak" if kill_rate < cfg.thresholds.mutation_floor else "ok"
    )
    result = {
        "task_id": task_id,
        "mutants": [
            {"file": m.file, "line": m.line_no, "rule": m.rule,
             "original": m.original.strip()[:120], "killed": m.killed}
            for m in mutants
        ],
        "killed": killed,
        "total": len(mutants),
        "kill_rate": round(kill_rate, 3),
        "status": status,
        "target": cfg.thresholds.mutation_target,
        "floor": cfg.thresholds.mutation_floor,
        "duration_sec": round(time.time() - t0, 1),
    }
    (stage / "mutation-report.json").write_text(json.dumps(result, indent=2))
    ctx.write_stage(f"mutate-{task_id}", result)
    ctx.log("S7b", f"{task_id}: kill_rate={kill_rate:.0%} ({killed}/{len(mutants)}) status={status}")
    return result
