# Deploy A New Service To This Coolify Host

Use this reference when a project wants to run on the Hetzner/Coolify box at `100.67.235.43`.

## Host Facts

- Host/IP: `100.67.235.43`
- SSH: `ssh -A "100.67.235.43"`
- Coolify UI: `http://100.67.235.43:8000`
- Coolify server resource: `localhost`
- Current default project: `My first project`
- Current default environment: `production`

Coolify owns service lifecycle. Avoid leaving manually started host processes or orphaned Docker Compose stacks running beside Coolify.

## Pick A Deployment Mode

Prefer these in order:

1. Git-backed Coolify application: best when the repo is accessible to Coolify and future pushes should deploy automatically.
2. Git-backed Docker Compose service: best when the app needs multiple containers or explicit volumes/networks.
3. Local-path custom Compose service: acceptable for fast bootstrap when source has been synced to `/opt/<name>` manually.
4. Standalone `docker compose up`: temporary only; migrate into Coolify before calling the system deployed.

If unsure, use a single-container Dockerfile app for simple web services and a Compose service for anything with persistent volumes, workers, or sidecars.

## Project-Side Requirements

Every project should provide one of:

- `Dockerfile` for a single app container.
- `compose.yml` for one or more services.

Also provide, when relevant:

- `.dockerignore`
- `.env.example` or `.env.production.example` with names only, no secrets
- health endpoint, usually `/api/health` or `/health`
- explicit exposed port
- named volumes for persistent paths
- scheduled task commands, if autonomy/background jobs are needed

Do not put API keys, database passwords, S3 secrets, SSH keys, OAuth secrets, or Tigris credentials into Git.

## Recommended Compose Shape

For local-path custom Compose, use this pattern and adapt names/paths:

```yaml
services:
  app:
    build:
      context: /opt/my-service
      dockerfile: Dockerfile
    restart: unless-stopped
    environment:
      NODE_ENV: production
      PORT: "3000"
    ports:
      - "3001:3000"
    volumes:
      - my-service-data:/app/data
    healthcheck:
      test: ["CMD", "sh", "-lc", "wget -qO- http://127.0.0.1:3000/api/health || exit 1"]
      interval: 30s
      timeout: 5s
      start_period: 15s
      retries: 3

volumes:
  my-service-data:
```

Use a unique public host port. Check before choosing one:

```bash
ssh -A "100.67.235.43" 'sudo ss -ltnp'
```

## Sync Source For Local-Path Deployments

If using local-path Compose, put source under `/opt/<service-name>`:

```bash
ssh -A "100.67.235.43" 'sudo mkdir -p /opt/my-service && sudo chown $USER:$USER /opt/my-service'
rsync -az --delete --exclude .git --exclude node_modules --exclude .env ./ 100.67.235.43:/opt/my-service/
```

For Git-backed Coolify apps, do not rely on `/opt`; configure the repository/source in Coolify instead.

## Create The Resource In Coolify

Prefer the UI when practical:

1. Open `http://100.67.235.43:8000`.
2. Select project/environment.
3. Add Resource.
4. Choose Git repository, Dockerfile, or Docker Compose as appropriate.
5. Set environment variables in Coolify.
6. Add persistent volumes.
7. Deploy.

If using the API, keep it temporary:

- Enable API only for the operation if disabled.
- Create a short-lived token.
- Call the relevant route.
- Revoke the token.
- Disable API again if it was disabled before.

Useful API routes:

- `GET /api/v1/projects`
- `GET /api/v1/servers`
- `POST /api/v1/applications/public`
- `POST /api/v1/applications/dockerfile`
- `POST /api/v1/services`
- `POST /api/v1/services/{uuid}/scheduled-tasks`

## Persistent Storage Rules

Before deployment, identify all paths that must survive restart/redeploy. Examples:

- uploaded files
- SQLite/LibSQL databases
- Fluree ledgers
- cache that cannot be rebuilt
- generated documents
- agent memory/workspace files

Mount each durable path as a named volume or bind mount. Verify after deploy:

```bash
ssh -A "100.67.235.43" 'sudo docker inspect <container> --format "{{range .Mounts}}{{.Type}}\t{{.Name}}\t{{.Destination}}\n{{end}}"'
```

Files outside mounted paths are disposable.

## Scheduled Tasks

Use Coolify scheduled tasks for recurring app commands. Do not add host crontabs unless the user explicitly asks.

For each schedule, document:

- task name
- cron expression
- target container
- command
- expected output/artifacts
- env vars required

Verify schedules:

```bash
ssh -A "100.67.235.43" 'sudo docker exec coolify-db sh -lc '\''psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select id,name,command,frequency,container,enabled,service_id,application_id from scheduled_tasks order by id;"'\'''
```

## Post-Deploy Verification

Run these checks before saying it is done:

```bash
ssh -A "100.67.235.43" 'sudo docker ps --format "{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"'
ssh -A "100.67.235.43" 'sudo docker inspect <container> --format "{{json .Config.Labels}}"'
ssh -A "100.67.235.43" 'sudo docker inspect <container> --format "{{range .Mounts}}{{.Type}}\t{{.Name}}\t{{.Destination}}\n{{end}}"'
curl -fsS http://100.67.235.43:<public-port>/api/health
```

The labels should include `coolify.managed=true`. If they do not, the service is probably not managed by Coolify.

## Update A Service

For Git-backed resources, deploy through Coolify after pushing code.

For local-path resources:

1. Sync the repo to `/opt/<service-name>`.
2. Redeploy/restart through Coolify.
3. Verify the running image/container changed as expected.

Do not use `docker compose up` manually for permanent updates once Coolify owns the resource.

## Document The Deployment

For each durable project deployment, add a project-specific reference under this skill's `references/` directory, modeled after `mneme-5090.md`.

Include:

- host/IP and public URL
- Coolify project/environment/resource name
- resource UUID and container name
- source mode: Git-backed or local-path
- source path or repository
- exposed ports/domains
- persistent volumes and mounted paths
- scheduled tasks
- backup status
- known caveats

Never include secrets.
