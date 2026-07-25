---
name: coolify
version: 1.0.0
description: |
  Use when operating Coolify on the Hetzner host, deploying or debugging apps/services there, checking what is running, managing scheduled tasks, inspecting persistent volumes, or documenting Coolify resources. Triggers include Coolify, Hetzner box, deployed service, run this repo on the box, scheduled task, persistent volume, restart, redeploy, and public IP 100.67.235.43.
triggers:
  - "deploy this with Coolify"
  - "run this on the Hetzner box"
  - "is this served from Coolify?"
  - "will files survive restart?"
  - "add a Coolify scheduled task"
  - "document this Coolify deployment"
  - "what is running on 100.67.235.43?"
tools:
  - read
  - write
  - bash
mutating: true
---

# Coolify Operations

Use this skill for self-hosted Coolify operations on the Hetzner host used by this project, for deploying new services there from other repositories, and for documenting app/service deployments managed by Coolify.

## Contract

- Treat Coolify as the source of truth for app/service lifecycle when a resource is registered there.
- Do not create orphaned Docker Compose deployments beside Coolify unless explicitly using them as a temporary bootstrap step.
- Keep secrets out of Git, skill files, references, command output, and final responses.
- Verify the actual Docker state, Coolify resource state, public endpoint, and persistence model before declaring a service healthy.
- For new deployments, create a reusable project-side deployment file first, then register it as a Coolify resource.

The downstream agent should treat this skill as operational instructions plus references. Reference files are deployment facts and examples, not global policy, unless this `SKILL.md` explicitly says to apply them.

## Host Access

- Host/IP: `100.67.235.43`
- SSH: `ssh -A "100.67.235.43"`
- Coolify UI: `http://100.67.235.43:8000`
- Public app ports may be bound directly by Coolify-managed containers, depending on the resource.

Use `sudo` for Docker and Coolify database inspection on the host.

## What Runs There

The host is a Coolify-managed Docker server. Core Coolify containers normally include:

- `coolify`
- `coolify-db` for Coolify's own PostgreSQL metadata
- `coolify-redis`
- `coolify-realtime`
- `coolify-proxy`
- `coolify-sentinel`

Application resources should show as Coolify-managed containers with labels such as `coolify.managed=true`, `coolify.type=service`, or `coolify.type=application`.

## Deploying New Things

For any new project, read `references/deploy-new-service.md` before taking action. The portable default is:

1. Add or verify a `Dockerfile` or `compose.yml` in the project repo.
2. Keep secrets in Coolify environment variables, not Git.
3. Use named volumes for durable state.
4. Register the app/service in Coolify.
5. Verify Coolify labels, public endpoint, mounted volumes, logs, and restart behavior.

Prefer Git-backed Coolify applications when the repository is accessible from the host and future pushes should deploy automatically. Use local-path custom Compose only when Git integration is not set up yet or the user explicitly wants a quick/manual deployment.

## Phases

### 1. Identify The Existing State

Check whether the service already exists in Coolify and whether any orphaned host processes or manual Compose stacks are using the same ports.

```bash
ssh -A "100.67.235.43" 'sudo docker ps --format "{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"'
ssh -A "100.67.235.43" 'sudo ss -ltnp'
```

If a service is already Coolify-managed, use Coolify for lifecycle changes. Do not replace it with manual Docker unless the user explicitly asks.

### 2. Choose Deployment Mode

Use `references/deploy-new-service.md` to choose between Git-backed application, Git-backed Compose, local-path Compose, or temporary manual Compose.

Default to Git-backed Coolify deployments for reusable services. Use local `/opt/<service>` source sync only as a bootstrap or when Git integration is unavailable.

### 3. Prepare The Project

Add the minimal project-side deployment files needed for Coolify:

- `Dockerfile` or `compose.yml`
- `.dockerignore`
- env example with variable names only
- health endpoint or healthcheck
- named volumes for durable paths

Keep secrets and provider keys in Coolify environment variables or external secret storage.

### 4. Register Or Update The Coolify Resource

Prefer the Coolify UI for ordinary changes. Use the API only when automation is needed, and only with a short-lived token that is revoked after use.

When registering via custom Compose, ensure the created container has Coolify labels. A running container without `coolify.managed=true` is not a finished Coolify deployment.

### 5. Verify Runtime And Persistence

Verify the public endpoint, logs, labels, mounted volumes, and scheduled tasks. Restart or redeploy once if persistence is central to the task.

### 6. Write A Deployment Reference

For each durable deployment, create or update `references/<service-name>.md` under this skill. The reference must let a future agent inspect, update, restart, and reason about persistence without relying on chat history.

## When To Use

- User asks whether something is running in Coolify.
- User asks to deploy, restart, stop, schedule, or inspect a Coolify service.
- User asks to run another repo/project/service on this Hetzner/Coolify box.
- User asks whether files survive restart/redeploy.
- User asks for the Coolify UI, IP, SSH access, or operational details for the Hetzner box.
- User asks to document deployment state for future agents.

## When Not To Use

- Do not use for Fluree graph modeling or queries except as deployment context; use the `fluree` skill.
- Do not use for generic Docker work unrelated to Coolify-managed resources.
- Do not use for Cloudflare setup unless the task explicitly involves routing Coolify services through Cloudflare.

## Basic Inspection

Run these over SSH:

```bash
sudo docker ps --format "{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"
sudo docker inspect <container> --format '{{json .Config.Labels}}'
sudo docker inspect <container> --format '{{range .Mounts}}{{.Type}}\t{{.Name}}\t{{.Destination}}\n{{end}}'
```

Coolify metadata lives in `coolify-db`. Use it only for read-only inspection unless there is no API/UI path and the user has asked for the change.

```bash
sudo docker exec coolify-db sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select uuid,name from services order by id;"'
sudo docker exec coolify-db sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select id,name,command,frequency,container,enabled from scheduled_tasks order by id;"'
```

## Coolify API

Coolify's API may be disabled by default. Prefer the UI for routine changes. If automation is necessary:

- Create a short-lived token.
- Enable the API only for the operation.
- Revoke the token after use.
- Disable the API again if it was disabled before.
- Never print bearer tokens or store them in repo files.

Useful routes, when API is enabled:

- `POST /api/v1/applications/public`
- `POST /api/v1/applications/dockerfile`
- `POST /api/v1/services`
- `GET /api/v1/projects`
- `GET /api/v1/servers`
- `GET /api/v1/resources`
- `GET /api/v1/services/{uuid}`
- `POST /api/v1/services/{uuid}/start`
- `POST /api/v1/services/{uuid}/stop`
- `POST /api/v1/services/{uuid}/scheduled-tasks`

If an API operation requires enabling Coolify's API in `instance_settings`, restore the prior state after the operation. Remove temporary token files from `/tmp` and delete temporary database tokens.

## Persistence Checks

For any service, verify persistence by inspecting mounts, not by assuming a path is durable.

```bash
sudo docker inspect <container> --format '{{range .Mounts}}{{.Type}}\t{{.Name}}\t{{.Destination}}\n{{end}}'
sudo docker volume ls --format "{{.Name}}" | sort
```

Files survive restart/reboot/redeploy only when written to mounted volumes or external storage. Files written elsewhere inside a container can be lost on rebuild or replacement.

## Scheduled Tasks

Coolify scheduled tasks are attached to applications or services. Check both Coolify UI and the database when debugging:

```bash
sudo docker exec coolify-db sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select id,name,command,frequency,container,enabled,service_id,application_id from scheduled_tasks order by id;"'
```

After adding a schedule, verify:

- It appears under the intended Coolify resource.
- The target container name matches the service/application sub-resource.
- The command succeeds when run manually inside the same container.
- Logs or output artifacts confirm execution.

## Deployment References

Read deployment-specific references before making assumptions:

- `references/deploy-new-service.md` for deploying other projects to this Coolify host.
- `references/mneme-5090.md` for the current Mneme-5090 deployment.

When copying this skill to another project, keep `deploy-new-service.md` and add a new project-specific reference. Replace or remove `mneme-5090.md` if that project should not know about Mneme.

## Verification

Before reporting success, check:

- Coolify resource exists and is `running:healthy` or otherwise intentionally stopped.
- Docker container has Coolify labels and is not an orphaned manual Compose container.
- Public endpoint responds, if the service is public.
- Required persistent paths are mounted.
- Scheduled tasks exist and are enabled, if autonomy/scheduling was requested.
- Any temporary API tokens/files were removed.

Skill quality verification:

- `SKILL.md` has frontmatter, contract, phases, when-to-use, when-not-to-use, verification, output format, and filing rules.
- `references/deploy-new-service.md` gives enough information for another repo to deploy itself without chat history.
- Project-specific references contain deployment facts but no secrets.
- `EVAL.md` documents representative routing/quality checks.

## Filing Rules

This skill writes durable knowledge only when documenting deployments or updating project-side deployment files.

- Reusable deployment guidance lives in `references/deploy-new-service.md`.
- Host-specific or service-specific facts live in `references/<service-name>.md`.
- New service references should be lowercase hyphenated, such as `references/my-service.md`.
- Update an existing reference when the deployment changes; create a new reference for a new service.
- Never write secrets, bearer tokens, private keys, Tigris secret keys, or provider API keys into references.

## Output Format

When summarizing Coolify work, include:

- Resource name and UUID when useful.
- Container name.
- Public URL or port.
- Persistence status.
- Schedule status, if relevant.
- Any caveats, especially missing secrets, disabled backups, or manually synced source directories.
