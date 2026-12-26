# L5 freeze (2026-12-25)

Nothing below may change until the verdict is written, except by a deviation recorded in PROTOCOL_L5.md.

| Item | Value |
|---|---|
| Product | `demo-layer0.9`, `b5d496ee3299d8873adcd372467943190ce28f61` |
| Harness branch | `l5/harness` |
| Planner and selector | qwen2.5:7b, temperature 0, configuration D |
| O4 questions | written after this freeze with AUTHOR_PROMPT.md; the sha256 is recorded in the verdict |

## Files (sha256, LF line endings)

- `research/layer5/PROTOCOL_L5.md` `ea611008c8726b1347d7bc21fc71f992559732aef25a1260d4cd7852633f7e85`
- `research/layer5/AUTHOR_PROMPT.md` `9fb1d2c9574f2daa4241333ad53725b296d0288fce5f2652de372f61c8d885a4`
- `research/layer5/GRADER_PROMPT.md` `170e27d559b286dd2f8c2d42891f0e00070aede5edf57b5d7389b22814d95f1c`
- `research/layer5/report.py` `20b82c7e158794fb05c3db21c631531167f0d2b4f122f8233d50fe5143a6b1a2`
- `research/layer5/run_l5o.py` `15aca79d9fa5309c3aa381b98ed34201f8faa07e5513f0f0fee96e2bbb05482d`
- `research/layer5/tests/attacks.py` `4f7ff41cd625e3a5b79fc8b52bc08b65b9062c94224b4ac384e5383666d0cd47`
- `research/layer5/tests/conftest.py` `769553b377f4ae41578da1ae6292e0aa284761fd2c2c479bf29cf9c7e33d6675`
- `research/layer5/tests/test_l5_gates.py` `2ba0f5aa1077789569ec4c1e50dd68fe5a0b64c35226a29cb415142eeb147747`

`PROTOCOL_L5.md` and `run_l5o.py` were pinned again under L5-D1 on 2026-12-26, before O4.

`PROTOCOL_L5.md` was pinned again on 2026-12-26 to record L5-D2 (question author and graders).
