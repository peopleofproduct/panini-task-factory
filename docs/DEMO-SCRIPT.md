# Demo narration script — record voiceover, attach to docs/demo.mp4

The video (`vhs docs/demo.tape` → `docs/demo.mp4`) shows real commands producing
real output — **no API cost**: replay backend + local Docker + the completed
live-run artifacts. Target runtime ~3–4 min. Read each scene's voiceover while
the matching footage plays; pause beats are noted.

---

## Scene 1 — repo tour (~15 s)

*On screen: `ls tasks/ examples/golden/`*

> "Panini Task Factory is a pipeline that generates realistic, novel coding
> tasks — the kind used to evaluate AI agents. Five hand-built golden tasks
> ship in the repo, plus one the factory generated entirely by itself."

## Scene 2 — preflight (~15 s)

*On screen: `factory preflight` → green GO checks*

> "One free command checks the whole environment — clone, venv, Docker, config.
> No API key needed for anything you're about to see."

## Scene 3 — offline replay run (~25 s)

*On screen: `PANINI_OFFLINE=1 ... factory run --n 2`, then `verdicts.json`*

> "The full pipeline runs end-to-end on a deterministic replay backend — ideate,
> novelty gates, spec, implement, test generation, validation — with zero API
> calls. Every verdict is real: Docker runs the actual tests."

## Scene 4 — the live run (~35 s) ← the money shot, slow down

*On screen: cost lines from `runs/20261207-024414/factory.log`, then `verdicts.json`*

> "And here's a real paid run that already happened. Twenty-one proposals,
> ten rejected by the novelty gate — most by a free grep against upstream,
> before a single paid judge call. Three candidates selected, one packaged.
> Total cost: one dollar eleven cents, measured by the pipeline's own
> token accounting."

## Scene 5 — the shipped package (~25 s)

*On screen: `find tasks/zod-issn`, `instruction.md`, `expectTypeOf` count*

> "This is what ships: a complete Harbor task — spec, patch, and a blind
> test file the solution-writer never saw. Nine type-level assertions.
> An ISSN checksum validator for zod — a feature zod doesn't have today."

## Scene 6 — the receipts (~15 s)

*On screen: the closing comment lines*

> "Null-patch zero. Oracle one-point-zero three times. Partial credit zero —
> a half-solution earns nothing. Ten of twelve planted bugs caught.
> Clone it, run it — no key, no API call, no trust required."

---

## Recording tips

- Record audio in one pass; the on-screen beats give you ~2–4 s pauses naturally.
- If a scene runs long, cut video dead-time rather than rushing the read —
  the Sleeps already pace the typing.
- Alternative to voice: upload the mp4 as-is — the on-screen `#` comment lines
  carry the same narration.
