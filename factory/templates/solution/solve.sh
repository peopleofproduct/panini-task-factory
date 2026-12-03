#!/bin/bash
set -euo pipefail
cd {{workdir}}
git apply /solution/solution.patch
{{build_cmd}}
