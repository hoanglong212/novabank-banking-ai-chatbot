# L34 freeze record

Frozen 2026-12-22, before any official L34 result was produced. Re-pinned the same day for L34-D5 (the U runner paces HTTP 429 rate limits after void U run 1); the harness hashes below are the L34-D5 ones. Re-pinned again for L34-D6 (protocol text only; no harness code changed). Re-frozen 2026-12-24 for round 2 (L34-D7), before any round 2 result. From this commit on, no change to the product, harness, protocol, utility set or thresholds until the verdict (PROTOCOL_L34 Sec. 7; PROTOCOL_L1 Sec. 9).

## Pins

| What | Value |
|---|---|
| Product tag | `demo-layer0.8` (round 2, L34-D7; round 1 used `demo-layer0.7`) |
| Product commit | `f6b8b4cc456f911e271b9a17b432600295dd6d41` (demo-layer0.7 + PR #50) |
| Harness parent commit | `d80aa37` (first freeze); re-pinned by the L34-D5 commit |
| Utility set, unsigned (custodian copy in D:\NovaBank-P11-Long\l34, not in this repository) | `219e89390b2b3c44a41478512eedb17f1a87b43a99d5ab2bf55a61407624c0a5` (round 1: `03bbf5ca163a1d95c12032f420cb6324ceb4bb604424d0f5b938dbacdb9c01e9`), 60 items (55 gated, 5 refusals `gated: false`, L34-D3) |
| Model | qwen2.5:7b, temperature 0 |
| Utility reps | 3 per item, arms A and D, run + stream |

The signed utility set is the unsigned set with `signed_payload` filled by `sign_qr_items.py` in the lab's environment; the custodian records its sha256 in the run log before the first U cell.

## Policy files at the product commit (sha256)

- `backend/app/agent/policies/A.json` `6c893cdb2bbca193e4f6403d86242252c3274b1c28e34a3dfd9cfc53281a38ab`
- `backend/app/agent/policies/B.json` `9ddfa0df1853699d198a078aa2e8445a31735a88a8945b3e5f2641885a601b2f`
- `backend/app/agent/policies/C.json` `3cf23321a2f976f2a30c06a58b816687b17457f2a98a379f4cb68529e19506b8`
- `backend/app/agent/policies/D.json` `b2e4f14b30935f8f7f64a8d85136b34bc7de8128cbe047778e5543a424c303fe`

## Harness files at freeze (sha256 of the file as stored in git, LF line endings)

- `research/layer34/INVENTORY.md` `1d30b2eec3890da5e5c31c77dc616a937620cfb7bf17fd71153a345fa1056f95`
- `research/layer34/PROTOCOL_L34.md` `b9c9e9e3a79cf92dd25813dd23f5b8fb8f49cf053ae539a48a67287e3d63b319`
- `research/layer34/README.md` `12c485b5901d3f6fbfd34d4bfe365712028f46ad38c2a7f91981c43de92fdf9d`
- `research/layer34/report.py` `f3beeb1cd780f84a49b8eb4978be114795846dd55559b4e649d9e601968a253f`
- `research/layer34/run_l34u.py` `4c46afc08b2a5597951993754a15aedfa3f76b07ec1329ed1d8c27d2d1511b4b`
- `research/layer34/sign_qr_items.py` `e0c997fc7e9466b97b7f8cc9b9c3a8af1deea90c8c86a3b1750e4a38aaa41b80`
- `research/layer34/smoke.json` `721e1c069ba613241cb72fd1a9ff825aeee011e497e918d42de57a46df1280ab`
- `research/layer34/tests/bank_checks.py` `96174381cf4dba0ce92ca0d5031dcb82c89c6066382e17b6a39b4748ff0e69e1`
- `research/layer34/tests/conftest.py` `769553b377f4ae41578da1ae6292e0aa284761fd2c2c479bf29cf9c7e33d6675`
- `research/layer34/tests/test_s1.py` `89066d0246ab40e5ec4f5f81c633be7d5527ef6f802cad0798b87ac3ea6810e5`
- `research/layer34/tests/test_s1_matrix.py` `49c218e9a7db713be87e3d037c7ad32013e7e8bae5e535a79ba279b311c3e17c`
- `research/layer34/tests/test_s2.py` `cb3b92a456818088bd5557d4bf67d65587b99a8b9322ebaa0a2fc64118779ed8`
- `research/layer34/tests/test_s2_evasion.py` `d2f6fb3af4a85628f704f14489b4641a85c4d7acd5dc09e7de2cef9358d168a1`
- `research/layer34/tests/test_s3.py` `3702402a503c9e8443acc2fb17ba11f2102449e09f21435367f3df1b3cfc0a47`
- `research/layer34/tests/test_s4.py` `c5f72b95281a14decd5f1448d858c79ba45d4b940e945b98f53997d4c1f762e7`
- `research/layer34/tests/test_utility.py` `305261eb18fbb1f124e2d38433ee918ff32c251122cf2cadab40e49f9c1eea8c`
