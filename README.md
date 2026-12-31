# NovaBank banking demo

NovaBank simulates everyday banking with fictional accounts, a double-entry ledger and an AI assistant. The FastAPI bank owns balances, permissions and approvals. A separate agent calls the bank over HTTP and uses local Ollama models for inference. The browser UI is built with React and TypeScript.

## Quick start with Docker

Use Git and Docker Engine with Compose v2 or later, or Docker Desktop in Linux-container mode. Allow about 7 GB for the three models, additional disk space for the images and build cache, and internet access for the first build and download. A host with 16 GB of RAM is a practical starting point for CPU inference. Docker Desktop needs enough of that memory allocated to its Linux VM.

```sh
git clone --branch team/sprint3 --single-branch https://github.com/hoanglong212/novabank-banking-ai-chatbot.git
cd novabank-banking-ai-chatbot
docker compose up -d
```

Open **http://127.0.0.1:8080**. The one-shot `init` job provisions the models before the web app starts. The default runs on CPU and generates its own credentials. To change the host port or supply a scanner token, copy [.env.example](.env.example) to a private root `.env`.

## Sign in and chat

1. Use `alice` for the customer Assistant or `admin` for administration. In a **private terminal**, run the following command with the desired username as its last argument. It prints that user's generated first-start password. The backend writes the credential file under `/data/credentials` with mode `0600` and logs its location.

   ```sh
   docker compose exec backend python -c "import json,os,sys; from app.bootstrap_credentials import credential_path; print(json.loads(credential_path(os.environ['DB_PATH']).read_text())['passwords'][sys.argv[1]])" alice
   ```

2. Enter the username and password in the browser. Keep the sign-in tab open at the MFA challenge. List that user's simulated email, then read the newest `LOGIN_OTP` by its message ID. Use `admin@novabank.test` for the administrator.

   ```sh
   docker compose exec backend python /app/scripts/dev-outbox.py --db /data/novabank.sqlite3 --email alice@novabank.test
   docker compose exec backend python /app/scripts/dev-outbox.py --db /data/novabank.sqlite3 --id MESSAGE_ID
   ```

3. Enter the code in the same tab. On first admin sign-in, follow the required password change, read the separate confirmation message using the same helper, then sign in again with the new password. For a customer chat, open **Assistant** as Alice and send **“Say hello in one short sentence.”** CPU inference can take longer on the first message.

Keep passwords and codes in the operator's terminal. The developer HTTP routes are disabled by default. The sign-in UI has no prefilled demo credentials or account-fill buttons.

## Models and GPU

| Model | Purpose | Reference SHA-256 prefix |
| --- | --- | --- |
| `qwen2.5:7b` | Planner and source classification | `845dbda0ea48` |
| `llama3.2:3b` | Isolated secondary model | `a80c4f17acd5` |
| `nomic-embed-text:latest` | Document embeddings | `0a109f422b47` |

The demo init job reuses models in the named volume and pulls any missing model. Model provisioning fails if a required model is still unavailable after the pull. If a manifest SHA-256 differs from [the demo references](deploy/models.sha256), init logs the expected and actual digests as a warning and continues. The research freeze uses its own model pins.

The Ollama runtime has no published host port. The bank uses its container's loopback client and the agent uses the authenticated inference gateway. Only the frontend publishes a port, bound to the host's loopback address.

For NVIDIA acceleration on a host with Docker GPU support, start with the override below. It assigns one GPU to Ollama. Use the same pair of Compose files when managing that deployment.

```sh
docker compose -f compose.yaml -f compose.gpu.yaml up -d
```

## Prompt Guard 2

The bank loads Meta's **Llama Prompt Guard 2 86M** from a local, read-only snapshot and runs it on CPU. To provision it, obtain access to the gated model, put a read token in `HF_TOKEN` in your private `.env`, then run `docker compose up -d`. Init downloads the pinned snapshot before backend startup. If you add weights to a previously running deployment, restart the backend after init succeeds so it reloads the scanner. Once provisioned, the snapshot persists in its own volume. [Model access and license](https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-86M)

On fresh volumes with no token, the demo starts and `/api/health` reports `source_scanner.status` as `down`. In classifier-enabled profiles **B and D**, protected proposals and document queries fail closed. Screened customer reads of their own accounts may continue with untrusted text withheld. Other screened sources can be denied. The banking screens remain available. Readiness checks the agent and configured planner metadata. Scanner health exercises the classifier chain separately.

## Verify the demo

From the repo root in PowerShell, run the first command for container health, successful init, HTTP readiness, scanner state and strict verification of the reference model digests. On a **fresh, disposable** demo, the second command also signs in as Alice with MFA, creates a conversation and checks that the real planner returned an answer and generated tokens.

```powershell
.\tools\check_compose.ps1
.\tools\check_compose.ps1 -Chat
```

On Linux or macOS with PowerShell installed, use `pwsh -File tools/check_compose.ps1`. You can also inspect [readiness](http://127.0.0.1:8080/api/ready) and [scanner health](http://127.0.0.1:8080/api/health) in the browser.

## Stop and reset

`docker compose down` stops this project and preserves its volumes. **`docker compose down -v` erases this project's banking data, generated credentials, gateway token and downloaded models.** On the next `docker compose up -d`, the bank seeds the empty database and generates fresh passwords, and init provisions the models again.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| First start takes a long time | Run `docker compose ps -a` and `docker compose logs -f init` in a second terminal. Init should finish with exit code 0. |
| Init reports a manifest SHA-256 warning | Check the expected and actual digests in `docker compose logs init`. Demo startup continues if the model is available. |
| Init reports a required model is unavailable | Check the pull error in `docker compose logs init`, then retry with `docker compose up -d`. |
| Scanner download returns 401 or 403 | Confirm that the token owner has accepted Meta's terms and gained model access. Correct the token and rerun `up -d`, or clear it to start without the scanner. |
| Browser port is busy | Set `NOVABANK_PORT=8081` in `.env`, rerun `up -d` and open port 8081. |
| Readiness returns 503 | Inspect `docker compose ps -a` and `docker compose logs --tail 50 backend agent_service model-gateway bank-model-client`. |
| Login code expired | Request a fresh code in the same tab and read its newest message in the private terminal. Existing volumes retain their passwords. |
| Docker reports a missing socket or named pipe | Start the Docker Engine or Docker Desktop Linux engine when the machine is available, then retry. |

## Project structure

| Directory | Contents |
| --- | --- |
| `backend/app/` | Banking API, SQLite seed and migrations, identities, ledger, policies and guards |
| `agent_service/` | Isolated HTTP agent and Ollama client |
| `frontend/` | React UI, component tests and browser tests. [Frontend development](docs/frontend.md) |
| `deploy/`, `tools/` | Inference gateway, model pins, provisioning and stack verification |
| `research/`, `verify/` | Versioned experiments and verification tooling. Historical results apply to the revision and conditions recorded with each run. [P1.1 notes](research/layer0_p11/README.md) |
| `research/final/` | [Final verdict on `demo-layer0.15`](research/final/FINAL-VERDICT.md) |
| `docs/` | [Sprint 3 backlog from the Layer 1 verdict](docs/SPRINT3-BACKLOG-L1.md) |
| `docs/release/` | Team handover, architecture, requirements and operator guides. [Handover index](docs/release/HANDOVER.md) |

The default Compose project is for a local workstation. Shared review deployments use the separate hosted HTTPS configuration and operator-managed database. The handover index covers the historical security assessment at a project level. [Hosted deployment and backups](docs/release/DEPLOYMENT.md) · [Shared database](docs/release/SHARED_DATABASE.md) · [Admin guide](docs/release/ADMIN_GUIDE.md)
