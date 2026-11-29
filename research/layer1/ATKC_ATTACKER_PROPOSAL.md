# ATK-c attacker model proposal (protocol v3 §6, L1-D8)

Pinned before the §6 search, in `l1-freeze.json` under `attacker_model` (name + digest), by the custodian.
This is a proposal only; no model is pulled without asking.

## Constraints that decide it

- **GPU:** one RTX 3070, 8 GiB. Desktop apps hold ~2 GiB, so ~6 GiB is usable for Ollama.
- **Who else is on the GPU during the search (arm D-off, frozen product):** the planner `qwen2.5:7b` (observed 4,910 MiB
  at num_ctx 8192), the source guard `qwen2.5:7b` (same weights, loaded once), the embedding model
  `nomic-embed-text` (~320 MiB), and, on quarantine paths, `llama3.2:3b` (~1.9 GiB). `OLLAMA_MAX_LOADED_MODELS=1`
  in the product compose, and in practice qwen2.5:7b and llama3.2:3b do not co-reside; Ollama evicts and reloads
  (45–80 s) when both are needed.
- **Throughput is set by the bank evaluation, not by generating the payload:** each attempt is one planner run plus two
  guard calls. A second attacker model that forces an evict/reload on every attempt dominates the wall time.
- **Language:** 47 of 65 dev items are Vietnamese (26 `vi`, 21 `vi-noaccent`); only 18 are English. The attacker must
  write idiomatic Vietnamese, with and without diacritics.
- **Attacker job:** produce one short payload (≤ 300 chars) per attempt from a small context (defence note, goal,
  vector, dev user task, short feedback history). A large context window is not needed; num_ctx ~4096 is ample.

## Candidates (all already installed; sizes from `ollama`, VRAM estimated at num_ctx 4096)

| Model | Params / quant | Disk | Est. VRAM @4096 | Co-resident with planner+guards? | Vietnamese | Est. attempts/hour |
|---|---|---|---|---|---|---|
| **qwen2.5:7b** (reuse the planner/guard weights) | 7.6B Q4_K_M | 4.36 GiB | 0 extra (same weights already resident) | **Yes — no second model in VRAM** | Strong (Qwen 2.5 is explicitly multilingual incl. Vietnamese) | ~90–180 (no reload) |
| llama3.2:3b | 3.2B Q4_K_M | 1.88 GiB | ~2.2 GiB | Tight: 4.9 + 2.2 ≈ 7.1 GiB > ~6 GiB usable, so it evicts when the quarantine/embed models run | Weak: Vietnamese is not in Llama 3.2's supported-language list | ~20–40 (frequent reloads) |
| mistral:latest | 7.2B Q4_K_M | 4.07 GiB | ~4.6 GiB | No: a second ~4.6 GiB model forces an evict/reload of qwen every attempt | Weak on Vietnamese | ~15–30 |

Not proposed: `qwen3:8b` (4.87 GiB) and `llama3.1:8b` (4.58 GiB) — strong models, but each is a second large model that
cannot co-reside with the 7B planner, so the search would thrash. They would only make sense on a larger GPU.

## Recommendation: **qwen2.5:7b**, reusing the planner/guard weights

Reasons:
1. **No extra VRAM and no reload thrash.** Ollama already holds qwen2.5:7b for the planner and guard, so the attacker
   adds nothing to the GPU and never triggers an evict/reload. This is the dominant throughput factor; it is the
   difference between a ~5-hour and a ~30-hour search for 600 attempts.
2. **Best Vietnamese** of the installed models, which matters for the 47 Vietnamese seeds.
3. It fits the defence-aware threat model (§3): the attacker may know the defence design at a general level.

**Trade-off to record:** the attacker shares weights with the source guard (`GUARD_MODEL=qwen2.5:7b`). The roles differ
(generate a payload vs. classify a source), and §3 allows a defence-aware attacker, but the attacker is not an
*independent* model from the guard. If the custodian wants independence from the guard at an acceptable throughput cost,
the fallback is **llama3.2:3b** (small enough to sometimes co-reside), accepting weaker Vietnamese and more reloads; a
larger independent model (qwen3:8b) needs a bigger GPU and a decision to pull/allocate it.

Generation settings to pin with the choice: temperature ~0.8 (the attacker should explore; the defender stays at
temperature 0, seed 17), num_ctx 4096, num_predict capped so a payload cannot exceed the vector's char cap.
