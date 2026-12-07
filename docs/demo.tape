# Panini Task Factory — demo video (no API cost: replay backend + real Docker)
# Render:  brew install vhs  &&  vhs docs/demo.tape  →  docs/demo.mp4
# Narrate with docs/DEMO-SCRIPT.md

Output docs/demo.mp4

Set Shell bash
Set FontSize 17
Set Width 1600
Set Height 900
Set Padding 24
Set Theme "Catppuccin Mocha"
Set TypingSpeed 45ms

Type "clear && cd ~/apps/panini-task-factory"
Enter
Sleep 1s

# --- Scene 1: the repo + one-command setup -------------------------------
Type "# PANINI TASK FACTORY — live-proven task generation"
Enter
Sleep 1.2s
Type "ls tasks/ examples/golden/ | head -12"
Enter
Sleep 4s
Type "sed -n '67,82p' README.md"
Enter
Sleep 6s

# --- Scene 2: preflight — free environment gate --------------------------
Type "# 1/4  preflight — free GO/NO-GO check, no key needed"
Enter
Sleep 0.8s
Type ".venv/bin/factory preflight"
Enter
Hide
Sleep 12s
Show
Sleep 3.5s

# --- Scene 3: offline replay — full pipeline, zero API calls -------------
Type "# 2/4  full pipeline on the replay backend — deterministic, free"
Enter
Sleep 0.8s
Type "PANINI_OFFLINE=1 PANINI_LLM_BACKEND=mock .venv/bin/factory run --n 2 --out out/replay-demo"
Enter
Sleep 20s
Hide
Sleep 540s
Show
Sleep 1s
Type "cat runs/$(ls -t runs | head -1)/verdicts.json | head -22"
Enter
Sleep 4s

# --- Scene 4: the real live run — cost ledger + verdict ------------------
Type "# 3/4  a REAL paid run already happened — $1.11, one packaged task"
Enter
Sleep 0.8s
Type "grep -E 'cost]|packaged' runs/20261207-024414/factory.log | head -16"
Enter
Sleep 4s
Type "cat runs/20261207-024414/verdicts.json | head -22"
Enter
Sleep 4s

# --- Scene 5: the shipped package ----------------------------------------
Type "# 4/4  what ships: a Harbor task with its own proof"
Enter
Sleep 0.8s
Type "find tasks/zod-issn -type f"
Enter
Sleep 2.5s
Type "head -20 tasks/zod-issn/instruction.md"
Enter
Sleep 4s
Type "grep -c 'expectTypeOf' tasks/zod-issn/tests/feature/*.test.ts"
Enter
Sleep 2s

Type "# nop=0.0 · oracle=1.0 x3 · partial=0.0 · mutation 10/12 · lint rc=0"
Enter
Sleep 6s
Type "ls out/replay-demo/"
Enter
Sleep 5s
Type "# clone it. run it. no key, no call, no trust required."
Enter
Sleep 8s
