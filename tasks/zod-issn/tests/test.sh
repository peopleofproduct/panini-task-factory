#!/bin/bash
# Verifier entrypoint. Copies feature tests into the source tree, runs the
# suite with the JSON reporter, and computes the reward.
# Installs/downloads NOTHING — all deps already live in the shared image.
set -uo pipefail

cd /app

cp /tests/feature/*.test.ts packages/zod/src/v4/classic/tests/

# Run the full project suite (includes the typecheck pass for expectTypeOf).
# Do not abort on failure: non-zero exit just means some tests failed.
pnpm vitest run --project zod --reporter=json --outputFile=/logs/verifier/results.json || true

node /tests/compute_reward.mjs \
  --results /logs/verifier/results.json \
  --fail-to-pass /tests/fail_to_pass.json \
  --pass-to-pass /tests/pass_to_pass.json \
  --reward-out /logs/verifier/reward.txt \
  --summary-out /logs/verifier/summary.json
