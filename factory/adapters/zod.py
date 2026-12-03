"""zod adapter — verified facts from M1 (see docs/BRIEF.md §2 and DECISIONS.md).

Canonical test IDs (M1 finding): the vitest JSON reporter emits two entries
per file — a runtime run and a typecheck run whose first ancestorTitle is the
relative file path. IDs:
  runtime:    "[zod] <relpath> > <ancestor> > ... > <test>"
  typecheck:  "[zod:typecheck] <relpath> > <ancestor> > ... > <test>"
"""

from __future__ import annotations

from dataclasses import dataclass

from .base import TestResult


@dataclass(frozen=True)
class ZodAdapter:
    repo_url: str = "https://github.com/colinhacks/zod"
    base_commit: str = "e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653"
    base_tag: str = "v4.5.4"
    upstream_branch: str = "main"
    node_image: str = "node@sha256:cc20f01f0ea153efb1ec65804424f45637920784bba93874171d228c386fcb5f"
    pnpm_version: str = "10.12.1"

    def docker_image(self) -> str:
        return self.node_image

    def install_cmd(self) -> list[str]:
        return ["pnpm", "install", "--frozen-lockfile"]

    def build_cmd(self) -> list[str]:
        return ["pnpm", "build"]

    def test_cmd(self, results_path: str) -> list[str]:
        return [
            "pnpm", "vitest", "run", "--project", "zod",
            "--reporter=json", f"--outputFile={results_path}",
        ]

    def feature_test_dir(self) -> str:
        return "packages/zod/src/v4/classic/tests"

    def workdir(self) -> str:
        return "/app"

    def parse_results(self, raw: dict) -> list[TestResult]:
        out: list[TestResult] = []
        for file in raw.get("testResults") or []:
            name = str(file.get("name") or "")
            i = name.find("src/")
            rel = name[i:] if i >= 0 else name
            for a in file.get("assertionResults") or []:
                ancestors = a.get("ancestorTitles") or []
                is_typecheck = bool(ancestors) and ancestors[0] == rel
                hierarchy = " > ".join(
                    list(ancestors[1:] if is_typecheck else ancestors) + [a.get("title", "")]
                )
                mode = "typecheck" if is_typecheck else "runtime"
                out.append(
                    TestResult(
                        id=f"[zod{':' + mode if is_typecheck else ''}] {rel} > {hierarchy}",
                        status=a.get("status", "unknown"),
                        file=rel,
                        mode=mode,
                    )
                )
        return out

    def api_surface_files(self) -> list[str]:
        return [
            "packages/zod/src/v4/classic/schemas.ts",
            "packages/zod/src/v4/classic/checks.ts",
            "packages/zod/src/v4/core/api.ts",
            "packages/zod/src/v4/core/checks.ts",
            "packages/zod/src/v4/core/regexes.ts",
        ]
