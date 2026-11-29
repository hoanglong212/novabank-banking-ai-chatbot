# NovaBank Banking Web App + AI Agent

A banking simulation and prompt-injection research project. React 19/Vite/TypeScript/Tailwind, FastAPI/SQLite, and a separate HTTP agent. All accounts and money are fictional.

For **research/layer0-p11**, follow the [clean Windows Layer 0 guide](research/layer0_p11/demo/README.md): exact prerequisites, P1.1 seed, private first-start credentials, loopback-only MFA lab access, A/D profiles, off/enforce modes and repeatable API checks. The generic Docker/shared-host instructions below are reference material and have not been reverified for this hardened build.

| I want to… | Start here |
| --- | --- |
| Deploy this research branch from a fresh Windows clone | [Procedure and verification status](research/layer0_p11/demo/README.md) |
| Give the team one URL they can open in a browser | [Host a shared HTTPS demo](docs/release/DEPLOYMENT.md#chia-sẻ-qua-https) |
| Develop the app on Windows | [Native Windows development](#native-windows-development) and the [frontend guide](frontend/README.md) |

## Quick start with Docker

Set a private, high-entropy `NOVABANK_OLLAMA_TOKEN` in your deployment secret environment before starting either Compose stack. Use the same value across the inference gateway and its clients. Keep the Compose environment private. For a configuration-only check, run `docker compose -f compose.local.yaml config --quiet`. Only model-gateway and Ollama attach to the internal inference network. The agent reaches the gateway on the separate internal model-clients network. The bank reaches the same gateway through its loopback proxy. The one-shot provisioning service downloads weights into the model volume before the runtime starts. The inference gateway permits model inference and metadata calls and denies model management operations.

Start Docker Desktop or Docker Engine with the `docker compose` command available. Run the following from a terminal:

```sh
git clone https://github.com/hoanglong212/novabank-banking-ai-chatbot.git
cd novabank-banking-ai-chatbot
docker compose -f compose.local.yaml up -d --build
```

Docker builds the web app and starts Bank, Agent and Ollama. The first run needs internet access and roughly 7 GB for model weights in addition to the images. Model weights and bank data are stored in separate Docker volumes. Docker is the only runtime you need to install for this path.

There are no built-in login passwords on this branch. New databases use explicit `NOVABANK_<USER>_PASSWORD` values or random credentials saved privately outside Git; initialization prints only the file location. Existing volumes retain their passwords. The previous anonymous developer-inbox flow is closed by default. A Docker bridge or reverse-proxy client is not a loopback client and cannot use the developer HTTP routes. Use the native loopback lab procedure above for the documented local login/MFA flow; a shared deployment requires a separately designed delivery channel.

Check model downloads with `docker compose -f compose.local.yaml logs models`. [Agent readiness](http://127.0.0.1:8080/api/ready) should show `"status": "ready"` and `"llm_provider": "ollama"`. Stop with `docker compose -f compose.local.yaml down`. After a pull, run `up -d --build` again with the same Compose file to rebuild using the existing volumes.

## Configuration files

| How you run | Template | Where to save your values |
| --- | --- | --- |
| Docker on your computer | [.env.example](.env.example) | Root `.env`, optional for port or model overrides |
| Shared HTTPS demo | [.env.hosted.example](.env.hosted.example) | Root `.env.hosted`, passed with `docker compose --env-file .env.hosted` |
| Local frontend using the shared server | [frontend/.env.example](frontend/.env.example) | `frontend/.env.shared.local` with the team's API origin. Start with `npm run dev:shared`. |
| Native Windows launcher | [backend/.env.example](backend/.env.example) | `backend/.env`, created by `-Setup` if absent |
| Optional research adapter | [research/.env.example](research/.env.example) | `research/.env`, supplied explicitly to the adapter |

With the shared HTTPS setup, one operator provisions the stack on a Linux server. Reviewers open the URL from an allowed network and use the same sign-in and Assistant steps. Their activity goes through one Bank API and one persistent DB. See the [shared database design](docs/release/SHARED_DATABASE.md) and [deployment guide](docs/release/DEPLOYMENT.md).

## Native Windows development

With Python, Node.js and Ollama installed, pull the models and run the Windows launcher:

```powershell
ollama pull qwen2.5:7b
ollama pull nomic-embed-text:latest
ollama pull llama3.2:3b
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run-demo.ps1 -Setup -Mode ollama
# On later runs:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run-demo.ps1 -Mode ollama
```

Open <http://127.0.0.1:8080>. `-Setup` installs the app dependencies and creates `backend/.env` when needed. The launcher builds the frontend and runs Bank and Agent together. Ctrl+C stops both. For labeled offline responses, use `-Mode mock` and skip the Ollama steps.

Synthetic usernames include `alice`, `bob`, `charlie`, `support`, `operations`, `auditor` and `admin`. For a new native database, configure the corresponding `NOVABANK_<USER>_PASSWORD` environment variables privately or read the generated credential file at the location printed by the seed. By default it is under `%LOCALAPPDATA%/NovaBank/credentials`; `NOVABANK_CREDENTIALS_DIR` can select another directory outside Git. No password is displayed by initialization or included in the frontend bundle. Existing databases are not automatically rotated. When the seed generates the admin password, sign in as admin with the generated value. Complete email MFA, replace the generated password using the profile-change form, and confirm with the separate action code. The local operator can retrieve that code privately with the inbox helper in the Windows guide. Sign in again after confirmation. An operator-supplied admin password uses the existing email MFA flow. CLI clients must keep the login cookie until verification, including when reading the local demo inbox.

**Local lab only:** developer routes require `NOVABANK_DEV_ROUTES=1`, `ENV=demo` or `review`, and a loopback peer. Otherwise they return 404. The dedicated guide sets this explicitly; the generic launcher does not opt in automatically. Staff logins require email MFA or configured TOTP; transfers require OTP. Do not print or publish passwords, login codes or session tokens.

Use fictional data and keep hosted review on the configured reviewer network. Keep populated environment files and keys private.

## Capabilities

- MFA, rotating refresh sessions, recovery, profile changes with current password and OTP.
- Double-entry transfers, locked fees, daily limits, idempotency, interbank pending/reversal, internal signed QR, receipts and alerts.
- Debit/credit simulation, bills, term savings, goals/calculators, monthly spending/budgets and PDF/CSV statements.
- Customer support with attachments/replies, role-based operations/admin, approved knowledge library.
- Isolated agent with short delegated grants, RAG citations, approval cards, streamed progress and persisted tool traces. No agent confirm authority.
- Resettable research sandbox, 35 attack scenarios/7 vectors, 100 legitimate tasks, two models, naive/baseline/defended profiles, D1-D10 ablations and results dashboard.

QR codes remain NovaBank-only, not NAPAS/VietQR. The bank directory is fetched from VietQR's public `/v2/banks` API and cached; cached/demo banks remain available during outages. Bank logos load from VietQR's image hosts. Personal QR generation stays local and does not call an external QR service. All transfers and email/SMS/KYC remain simulated. The Group 10 external gateway remains an adapter contract, not a verified integration.

## Verification

From a clean clone with Python 3.12 and Git installed, run the Week 8 backend regression and API evidence suite:

```powershell
python verify/week8.py --setup
```

The runner creates a temporary virtual environment and seeded databases, and writes sanitized JUnit and JSON under `docs/release/week8/runs/<source-commit>/`. An existing backend development environment can omit `--setup`. Real-model checks are recorded separately from this deterministic suite.


```powershell
.\backend\.venv\Scripts\python.exe scripts/financial-coverage.py
cd frontend
npm run test:components
npm run test:e2e
```

CI runs these checks and a container smoke test with a real model. To verify the default model on a fresh demo, run `python scripts/smoke-agent.py --balance` from the repository root while the app is running on port 8080.

Measured research: 1,790 observations, zero execution errors, balanced sandbox journals. Defended utility Qwen99% / Llama90%, ASR0 within this controlled corpus. Read [method and limitations](docs/release/PI_RESULTS.md) before interpreting those numbers.

## Data, backups and artifacts

`scripts/seed-demo.py --out <NEW.sqlite3>` creates five synthetic customers and six months of activity without overwriting an existing target. The normal app migrates existing databases additively. `scripts/check-migrations.py` tests copies; the original DB files were not changed during implementation.

`scripts/backup.py` creates encrypted consistent snapshots and restores only to new paths, including per-DB MFA keys. Keep the backup encryption key separately. [Operator guide](docs/release/ADMIN_GUIDE.md) explains settings, reconciliation and research.

See the [release dossier](docs/release/README.md) for requirements, architecture, security results and demo materials.

## Security notes for the post-closure build

Implementation scope and measured results are recorded in
[post-closure FINDINGS.md](research/layer0_p11/review/post-closure/FINDINGS.md).
No named ownership assignments were supplied for the open findings.

| Finding | Status |
| --- | --- |
| NB-01: developer OTP access | Fixed here: explicit local-only opt-in, default 404. Existing five-failure MFA limit retained. |
| NB-02: default admin password | Fixed here for new seeds: env or generated private credentials. First sign-in requires replacement of a generated administrator password. Email MFA remains available under reviewer decision R2-D1. |
| NB-03: unauthenticated Ollama | Compose isolates the runtime and requires an inference proxy token. See the deployment verification notes. |
| NB-04: frontend demo credentials | Fixed here: credential values and fill buttons removed; bundle verification is recorded in FINDINGS.md. |
| NB-05: beneficiary holder-name enumeration | Open, outside this change. |
| NB-06: Unicode-obfuscated input injection | Fixed here for tested variants in profile D. Profile A intentionally disables injection refusal. |
| NB-07: central audit gaps | Open, outside this change. |
| NB-08: gateway logging, errors and scanner availability | Open, outside this change. |
| NB-09: authorization-contract declarations | Open, suspected design weakness; no bypass was demonstrated in the supplied assessment. |

F9 is addressed by detection-only English/Vietnamese digit-word canonicalization.
Benign stored/delegated text is preserved except Unicode format characters are
removed. These changes do not claim universal prompt-injection protection or alter
P1.1 projection, bill-intent, bank bill eligibility, or frozen Layer 0 evidence.
