# Mneme-5090 Coolify Deployment

This reference documents the current deployment of the `becoming-agi` Mneme-5090 service on the Hetzner/Coolify host.

## Host

- Public IP used for access: `100.67.235.43`
- SSH: `ssh -A "100.67.235.43"`
- Coolify UI: `http://100.67.235.43:8000`
- App URL: `http://100.67.235.43:3000`
- Health URL: `http://100.67.235.43:3000/api/health`

## Coolify Resource

- Project: `My first project`
- Environment: `production`
- Resource type: service
- Resource name: `Mneme-5090`
- Resource UUID: `kfmpzdcvqfvbheun5ajcvs3h`
- Application sub-resource UUID: `enhj5b46z308s1zm8y7f5zh3`
- Managed container: `app-kfmpzdcvqfvbheun5ajcvs3h`
- Backup sub-resource/container: `tigris-backup-kfmpzdcvqfvbheun5ajcvs3h`

The old standalone Compose deployment was removed. The public app on port `3000` should be served by the Coolify-managed container, not by `mneme5090-app-1`.

Verify with:

```bash
ssh -A "100.67.235.43" 'sudo docker ps --format "{{.Names}}\t{{.Status}}\t{{.Ports}}" | grep -E "app-kfmp|mneme" || true'
```

Expected running container:

```text
app-kfmpzdcvqfvbheun5ajcvs3h    Up ... (healthy)    0.0.0.0:3000->3000/tcp
```

## Source And Build

- Source checkout on host: `/opt/mneme-5090`
- Coolify Compose builds from that local path using `/opt/mneme-5090/Dockerfile`.
- This was registered as a custom Coolify service, not as a GitHub-connected auto-deploy app.

Important consequence: pushing to GitHub alone does not redeploy this service. Sync `/opt/mneme-5090` or convert the resource to a Git-backed Coolify app before expecting automatic deploys from Git.

## Runtime Shape

- Bun/Hono app exposes port `3000`.
- Fluree v4 is installed inside the app image from the official release installer.
- Fluree runs inside the app container through `scripts/start-production.sh`.
- Fluree listens only on `127.0.0.1:8090` inside the app container.
- Fluree is not exposed publicly and is not running as the `fluree/server` Docker image.
- Fluree currently uses local file storage on the persistent Docker volume. `FLUREE_USE_CONNECTION_CONFIG` must be `true` before the app uses `fluree/connection.jsonld` S3 storage.

Verified Fluree version at setup time:

```text
fluree 4.1.0
```

Verified ledger at setup time:

```text
living-machines main t=5
```

## Persistent Volumes

Coolify created resource-prefixed Docker volumes. These are the durable paths for normal restarts, host reboots, and redeploys of the same Coolify resource:

- `kfmpzdcvqfvbheun5ajcvs3h_mneme5090-fluree-data` mounted at `/app/data/fluree`
- `kfmpzdcvqfvbheun5ajcvs3h_mneme5090-mneme-workspace` mounted at `/app/docs/mneme-5090`
- `kfmpzdcvqfvbheun5ajcvs3h_mneme5090-research-data` mounted at `/app/docs/research`

Verify mounts with:

```bash
ssh -A "100.67.235.43" 'sudo docker inspect app-kfmpzdcvqfvbheun5ajcvs3h --format "{{range .Mounts}}{{.Type}}\t{{.Name}}\t{{.Destination}}\n{{end}}"'
```

Files written outside those mounted paths are container-local and can be lost on rebuild/redeploy.

## Scheduled Research

A Coolify scheduled task is enabled for autonomous research and graph ingest.

- Task name: `Daily living-machine research + Fluree ingest`
- Frequency: `0 7 * * *`
- Time zone: host/Coolify default, currently UTC unless changed in Coolify
- Target container: `app`
- Command: `bun run research:living -- --limit=12 --per-query=3 && bun run research:ingest`

Verify with:

```bash
ssh -A "100.67.235.43" 'sudo docker exec coolify-db sh -lc '\''psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select id,name,command,frequency,container,enabled,service_id from scheduled_tasks order by id;"'\'''
```

The pipeline degrades when optional API keys are missing. For better research quality, configure runtime env vars through Coolify, not Git:

- `OPENROUTER_API_KEY` for DeepSeek/OpenRouter curation and Mneme reflection.
- `EXA_API_KEY` for Exa web/news discovery.
- `XAI_API_KEY` or `GROK_API_KEY` for Grok/X discovery.
- `GITHUB_TOKEN` for higher GitHub API rate limits.
- `HF_TOKEN` or `HUGGINGFACE_TOKEN` for Hugging Face authenticated requests.

## Tigris And Backups

Tigris/S3 backups are active through a Coolify-managed `tigris-backup` sidecar.

- Non-secret Fluree connection template: `fluree/connection.jsonld`
- Example env file: `.env.production.example`
- Backup sidecar image: `public.ecr.aws/aws-cli/aws-cli:latest`
- Bucket: `mneme-5090-backups`
- Prefix: `mneme-5090/`
- Endpoint: `https://t3.storage.dev`
- Interval: `86400` seconds
- Verified upload: `s3://mneme-5090-backups/mneme-5090/20260629T143430Z.tgz`
- Verified post-redeploy upload: `s3://mneme-5090-backups/mneme-5090/20260629T143846Z.tgz`

The sidecar archives these mounted volumes into one timestamped `.tgz` file per run:

- `/backup-source/fluree`
- `/backup-source/mneme-workspace`
- `/backup-source/research`

Inspect backup status:

```bash
ssh -A "100.67.235.43" 'sudo docker logs --tail 120 tigris-backup-kfmpzdcvqfvbheun5ajcvs3h'
```

List uploaded backups:

```bash
ssh -A "100.67.235.43" 'sudo docker exec tigris-backup-kfmpzdcvqfvbheun5ajcvs3h sh -lc '\''aws --endpoint-url "$TIGRIS_ENDPOINT_URL_S3" s3 ls "s3://$TIGRIS_BUCKET/mneme-5090/"'\'''
```

Never write Tigris access keys or secret keys into this reference, Git, shell history, or chat output.

## Common Checks

Health:

```bash
ssh -A "100.67.235.43" 'curl -fsS http://127.0.0.1:3000/api/health'
```

Public health:

```bash
curl -fsS http://100.67.235.43:3000/api/health
```

Fluree ledgers:

```bash
ssh -A "100.67.235.43" 'sudo docker exec app-kfmpzdcvqfvbheun5ajcvs3h sh -lc "cd \"$FLUREE_CWD\" && fluree list"'
```

Research graph route:

```bash
curl -I http://100.67.235.43:3000/research-graph.json
```

Coolify labels:

```bash
ssh -A "100.67.235.43" 'sudo docker inspect app-kfmpzdcvqfvbheun5ajcvs3h --format "{{json .Config.Labels}}"'
```

## Known Caveats

- Coolify itself uses PostgreSQL in `coolify-db`; Mneme does not use Postgres as its application database.
- The Coolify API was used temporarily for setup, then disabled again.
- The resource is Coolify-managed, but source sync is currently manual through `/opt/mneme-5090`.
- The app is served over plain HTTP on port `3000`; Cloudflare/TLS routing was intentionally skipped.
