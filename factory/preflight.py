"""`factory preflight` — free GO/NO-GO checks before any paid run (A8).

Every check is local and read-only. Prints one line per check and a final
verdict; exit 0 only when every required check passes. A missing API key is
reported as absent/present — never the value or its length.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .adapters import ADAPTERS
from .config import REPO_ROOT, load_config
from .images import image_tag

MIN_DISK_GB = 15


def _run(*args: str) -> tuple[int, str]:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=60)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        return -1, str(e)


def _check(name: str, ok: bool, detail: str, required: bool = True) -> dict:
    return {"check": name, "ok": ok, "detail": detail, "required": required}


def run(args) -> int:
    cfg = load_config(args.config)
    adapter = ADAPTERS["zod"]()
    results: list[dict] = []

    rc, out = _run("docker", "info", "--format", "{{.ServerVersion}}")
    results.append(_check("docker daemon", rc == 0, out.splitlines()[0] if out else "no response"))

    rc, out = _run("docker", "compose", "version", "--short")
    results.append(_check("compose v2", rc == 0, out.splitlines()[0] if out else "missing"))

    rc, out = _run("docker", "buildx", "version")
    if rc != 0:
        # harbor builds via `docker compose build` — the buildx CLI plugin is
        # optional when compose's own build path works
        rc2, out2 = _run("docker", "compose", "build", "--help")
        ok = rc2 == 0
        detail = "buildx alias absent; compose build available" if ok else out
    else:
        ok, detail = True, out.splitlines()[0]
    results.append(_check("image build path", ok, detail))

    harbor = REPO_ROOT / ".venv" / "bin" / "harbor"
    bin_ = str(harbor) if harbor.exists() else (shutil.which("harbor") or "harbor")
    rc, out = _run(bin_, "--version")
    ok = rc == 0 and "0.25" in out
    results.append(_check("harbor 0.25.x", ok, out.splitlines()[0] if out else "not on PATH"))

    free_gb = shutil.disk_usage(REPO_ROOT).free / 1e9
    results.append(_check(
        f"disk >= {MIN_DISK_GB} GB", free_gb >= MIN_DISK_GB, f"{free_gb:.1f} GB free"
    ))

    tag = image_tag(adapter)
    rc, out = _run("docker", "image", "inspect", tag, "--format", "{{.Id}}")
    results.append(_check("env image cached", rc == 0, f"{tag} {out[:19] if rc==0 else 'MISSING — run profile once'}"))

    cache = REPO_ROOT / "runs" / "_profile-cache" / cfg.repo.base_commit
    cached = (cache / "pass_to_pass.json").exists() and (cache / "quarantine.json").exists()
    results.append(_check(
        f"profile cache @{cfg.repo.base_commit[:7]}", cached,
        str(cache) if cached else "cold — first `factory run` builds it (~4 min)",
        required=False,  # warm = faster paid run; cold clone is still runnable
    ))

    key = os.environ.get("ANTHROPIC_API_KEY")
    results.append(_check(
        "ANTHROPIC_API_KEY", bool(key), "present" if key else "absent",
        required=False,  # absent is fine offline; NO-GO only for paid runs
    ))

    backend = os.environ.get("PANINI_LLM_BACKEND") or cfg.models.backend
    models_ok = all(getattr(cfg.models, f, None) for f in
                    ("ideate", "judge", "spec", "implement", "testgen", "repair"))
    results.append(_check(
        "models configured", models_ok,
        f"backend={backend} ideate={cfg.models.ideate} implement={cfg.models.implement}",
    ))

    budgets = cfg.pipeline.get("run_budget_usd"), cfg.pipeline.get("per_candidate_budget_usd")
    results.append(_check(
        "budgets set", all(budgets),
        f"run=${budgets[0]} per-candidate=${budgets[1]}",
    ))

    llm_cache = REPO_ROOT / "runs" / "_llm-cache"
    try:
        llm_cache.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=llm_cache, delete=True):
            pass
        cache_ok = True
    except OSError:
        cache_ok = False
    results.append(_check("llm cache writable", cache_ok, str(llm_cache)))

    rc, out = _run("git", "status", "--porcelain")
    dirty = [l for l in out.splitlines() if l.strip()] if rc == 0 else ["?"]
    results.append(_check(
        "git tree clean", not dirty, "clean" if not dirty else f"{len(dirty)} dirty paths",
        required=False,
    ))

    fixtures = REPO_ROOT / cfg.mock.get("fixtures_dir", "fixtures/llm")
    fx_ok = fixtures.is_dir() and any(fixtures.rglob("*.json"))
    results.append(_check(
        "mock fixtures", fx_ok, str(fixtures) if fx_ok else "MISSING",
        required=(backend == "mock"),
    ))

    results.append(_check(
        "PANINI_OFFLINE", True,
        os.environ.get("PANINI_OFFLINE", "unset"), required=False,
    ))

    print("\nfactory preflight — GO/NO-GO")
    print("=" * 60)
    for r in results:
        mark = "GO  " if r["ok"] else ("NOGO" if r["required"] else "warn")
        print(f"  [{mark}] {r['check']:<28} {r['detail']}")
    print("=" * 60)
    nogo = [r for r in results if not r["ok"] and r["required"]]
    if nogo:
        print(f"NO-GO: {len(nogo)} required check(s) failed")
        return 1
    print("GO (all required checks pass)")
    return 0
