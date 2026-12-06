#!/usr/bin/env node
// Reward computation for the verifier.
//
//   reward = 0.0                         if any pass_to_pass test is not "passed"
//   reward = ftp_passed / ftp_total      otherwise
//
// A missing results file, unreadable JSON, or any crash still writes 0.0 and a
// clear error — a run never returns null.

import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";

function arg(name, required = true) {
  const i = process.argv.indexOf(`--${name}`);
  const v = i >= 0 ? process.argv[i + 1] : undefined;
  if (required && !v) throw new Error(`missing --${name}`);
  return v;
}

const resultsPath = arg("results");
const ftpPath = arg("fail-to-pass");
const ptpPath = arg("pass-to-pass");
const rewardOut = arg("reward-out");
const summaryOut = arg("summary-out");

const summary = {
  reward: 0.0,
  fail_to_pass: { passed: [], failed: [], missing: [] },
  pass_to_pass: { not_passed: [], checked: 0 },
  error: null,
};

let reward = 0.0;
try {
  const ftp = JSON.parse(readFileSync(ftpPath, "utf8"));
  const ptp = JSON.parse(readFileSync(ptpPath, "utf8"));

  const raw = readFileSync(resultsPath, "utf8");
  const results = JSON.parse(raw);

  // Canonical test IDs. vitest emits TWO entries per file: the runtime run
  // (fullName = "describe > test") and the typecheck run (first ancestorTitle
  // is the relative file path). IDs:
  //   runtime:    "[zod] <relpath> > <ancestor> > <test>"
  //   typecheck:  "[zod:typecheck] <relpath> > <ancestor> > <test>"
  const statusById = new Map();
  for (const file of results.testResults ?? []) {
    const rel = String(file.name ?? "").replace(/^.*?(?=src\/)/, "");
    for (const a of file.assertionResults ?? []) {
      const ancestors = Array.isArray(a.ancestorTitles) ? a.ancestorTitles : [];
      const isTypecheck = ancestors[0] === rel;
      const hierarchy = (isTypecheck ? ancestors.slice(1) : ancestors)
        .concat(a.title ?? "")
        .join(" > ");
      const id = `[zod${isTypecheck ? ":typecheck" : ""}] ${rel} > ${hierarchy}`;
      // Duplicated test titles share one canonical id (22 dup titles in zod,
      // 44 collisions across runtime+typecheck). Conservative merge: any
      // non-"passed" occurrence wins so a failing duplicate can't be masked.
      const prev = statusById.get(id);
      if (prev === undefined || prev === "passed") statusById.set(id, a.status);
    }
  }

  for (const id of ptp) {
    summary.pass_to_pass.checked++;
    if (statusById.get(id) !== "passed") summary.pass_to_pass.not_passed.push(id);
  }
  for (const id of ftp) {
    const s = statusById.get(id);
    if (s === "passed") summary.fail_to_pass.passed.push(id);
    else if (s === undefined) summary.fail_to_pass.missing.push(id);
    else summary.fail_to_pass.failed.push(id);
  }

  if (summary.pass_to_pass.not_passed.length === 0 && ftp.length > 0) {
    reward = summary.fail_to_pass.passed.length / ftp.length;
  } else if (ftp.length === 0) {
    summary.error = "fail_to_pass list is empty";
  }
} catch (e) {
  summary.error = `reward computation failed: ${e?.message ?? e}`;
  reward = 0.0;
}

summary.reward = reward;
try {
  mkdirSync(dirname(rewardOut), { recursive: true });
  writeFileSync(rewardOut, `${reward}\n`);
  writeFileSync(summaryOut, JSON.stringify(summary, null, 2));
} catch (e) {
  console.error(`failed to write reward: ${e?.message ?? e}`);
  process.exitCode = 1;
}
console.log(`reward=${reward}`);
