# Aggy Ultimate Coolify Deployment

## Resource

- Host/IP: `100.67.235.43`
- Public URL: `https://aggy.assistedeverything.com`
- Health URL: `https://aggy.assistedeverything.com/api/health`
- Tailscale/direct URL: `http://100.67.235.43:3005`
- Coolify project/environment: `Becomin AI` / `production`
- Coolify resource name: `Aggy Ultimate`
- Resource UUID: `zlxfhsn6b1kcaqe5ypx6yxfj`
- Container name: `app-zlxfhsn6b1kcaqe5ypx6yxfj`
- Source mode: local-path custom Docker Compose, with `/opt/aggy-ultimate` maintained as a Git checkout
- Repository: `git@github.com:tobowers/aggy-ultimate.git`
- Source path on host: `/opt/aggy-ultimate`
- Project-side deployment files: `Dockerfile`, `compose.yml`, `.dockerignore`, `.env.example`

## Runtime

- Container app port: `3005`
- Public host port: `3005`
- Cloudflare Tunnel public hostname: `aggy.assistedeverything.com`
- Cloudflare Tunnel: `coolify-box` (`35e086fb-83cf-473d-98c6-8c801dfb95b8`) routes the hostname to `http://127.0.0.1:3005`.
- Runtime command: `bun src/server.ts`
- Docker base image: `oven/bun:1.3.14`
- Browser automation: Docker image installs `nodejs`, `agent-browser`, Chrome, and Chrome's Linux runtime libraries. Verify with `agent-browser --version` and an `agent-browser ... snapshot` smoke if Action/browser work fails.
- Action model: `telekom/GLM-5.2-Preview` (hardcoded in `src/mastra/agents/action.ts`, no env override).
- Monster model: `telekom/GLM-5.2-Preview` (hardcoded in `src/mastra/agents/monster.ts`, no env override).
- Myrtle model: `telekom/GLM-5.2-Preview` (hardcoded in `src/mastra/agents/myrtle.ts`, no env override).
- Changey model: `telekom/GLM-5.2-Preview` via a custom OpenCode `telekom` provider defined inline in `src/mastra/agents/changey.ts` (OpenAI-compatible, `TELEKOM_LLMHUB_API_KEY`).
- Coolify type: service
- Expected labels include `coolify.managed=true`, `coolify.type=service`, and `coolify.resourceName=aggy-ultimate`.

## Persistence

- Named volume: `zlxfhsn6b1kcaqe5ypx6yxfj_aggy-ultimate-workspace`
- Mounted path: `/app/aggy-workspace`
- Durable contents include Mastra LibSQL storage, file-backed Mastra observability traces at `/app/aggy-workspace/telemetry.duckdb`, workspace files, uploaded inbox files, generated workspace artifacts, search vector DBs, and FastEmbed cache.
- Changey named volume: `zlxfhsn6b1kcaqe5ypx6yxfj_aggy-ultimate-changey-worktree`
- Changey mounted path: `/app/changey-worktree`
- Changey's persistent Git checkout lives under `/app/changey-worktree/aggy-ultimate`. It is separate from both the running app image and the OKF workspace, and is used for code edits/commits/pushes.
- Files outside mounted paths are disposable across rebuild/replacement.

## Environment

- Runtime provider keys are stored as Coolify service environment variables.
- Provider keys must be stored without surrounding quote characters. A previous Action failure came from `XAI_API_KEY` / `GROK_API_KEY` values that included literal leading/trailing quotes, causing xAI to reject `grok-4.3` calls.
- `.env.example` in the repo lists variable names only.
- The generated Coolify `.env` also includes `CEREBRAS_API_KEY` for Aggy/Remember's Cerebras model.
- Changey Git writeback uses a GitHub deploy key stored as `CHANGEY_GIT_SSH_PRIVATE_KEY_B64` in Coolify env. Do not print or copy the key. The repo path/remote/branch are configured with `CHANGEY_REPO_PATH`, `CHANGEY_GIT_REMOTE`, and `CHANGEY_GIT_BRANCH`.
- Approved Aggy redeploys use a Coolify API token stored as `COOLIFY_API_TOKEN` with `COOLIFY_API_URL`, `COOLIFY_AGGY_SERVICE_UUID`, and `AGGY_PUBLIC_HEALTH_URL`. Aggy calls this only through the explicit `deploy_aggy` tool after user approval.
- `AGGY_PUBLIC_HEALTH_URL` should point at the Cloudflare hostname: `https://aggy.assistedeverything.com/api/health`.
- Do not commit `.env` or copy secrets into this reference.

## Code Change And Deploy Loop

- Changey edits/tests/commits/pushes in `/app/changey-worktree/aggy-ultimate`.
- Changey must ask Aggy for approval before a deploy/restart when the running server should pick up changes.
- Aggy asks the user. After explicit approval, Aggy calls `deploy_aggy`.
- `deploy_aggy` calls Coolify's service deployment API and polls `/api/health` before reporting success.

GitHub webhooks are not currently the deployment trigger because this resource is a Coolify custom service with local-path compose, not a first-class Git-backed application. Native GitHub webhooks should be added only after converting the resource to Git-backed Coolify deployment or adding a public/tunneled deployment endpoint that can update `/opt/aggy-ultimate` before rebuilding.

## Operations

- Inspect containers:

```bash
ssh -A "100.67.235.43" 'sudo docker ps --format "{{.Names}}\t{{.Status}}\t{{.Ports}}"'
```

- Inspect labels:

```bash
ssh -A "100.67.235.43" 'sudo docker inspect app-zlxfhsn6b1kcaqe5ypx6yxfj --format "{{json .Config.Labels}}"'
```

- Inspect mounts:

```bash
ssh -A "100.67.235.43" 'sudo docker inspect app-zlxfhsn6b1kcaqe5ypx6yxfj --format "{{range .Mounts}}{{.Type}}\t{{.Name}}\t{{.Destination}}\n{{end}}"'
```

- Update local-path deployment from Git:

```bash
ssh -A "100.67.235.43" 'git -C /opt/aggy-ultimate fetch origin main && git -C /opt/aggy-ultimate reset --hard origin/main'
ssh -A "100.67.235.43" 'sudo docker compose -f /data/coolify/services/zlxfhsn6b1kcaqe5ypx6yxfj/docker-compose.yml --env-file /data/coolify/services/zlxfhsn6b1kcaqe5ypx6yxfj/.env up -d --build app'
```

This rebuilds the existing Coolify-managed compose resource and preserves labels/volumes. Prefer the Coolify UI for routine redeploys if the resource is later converted to a first-class Git-backed application.

## Schedules And Backups

- Coolify scheduled tasks: none as of deployment.
- Backups: no Coolify backup task configured for `aggy-workspace`; persistence is currently local Docker volume only.

## Verification Snapshot

- Deployed on: 2026-06-30
- Updated from Git checkout on: 2026-07-04
- Last verified status: `running:healthy`
- Last verified health response: `{"ok":true}`
- Changey Git writeback: configured via deploy key and persistent worktree under `/app/changey-worktree/aggy-ultimate`.
- Action runtime: `kimi-for-coding/k2p7` smoke returned `action-kimi-ok`; `agent-browser` snapshot against Hacker News returned a non-empty accessibility tree.
- Trace persistence: `/mastra/api/observability/traces` returned persisted spans after container restart.

## Compose Interpolation Trap

For this custom-compose service, Coolify resolves `${VAR:-}` interpolations in the compose `environment:` block once (at registration or compose re-save) and stores the resolved literals in its `docker_compose` column. Deploys reuse that stored compose and regenerate only the `.env` file — and `environment:` entries override `env_file`. Consequence: any variable present in the environment block at bake time is frozen at its then-current value, shadowing all later UI env-var updates; variables added to Coolify env later (absent from the block) flow correctly via `env_file`. The STACKY_* lines were removed from `compose.yml`'s environment block for this reason (2026-07-08). When rotating a secret that is still listed in the environment block, also re-save the compose in the Coolify UI so the literal re-bakes — or better, delete the line from the block entirely.
