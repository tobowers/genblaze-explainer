# WTF Coolify Deployment

## Resource

- Host: `aggy-home`
- Public host IP: `77.42.94.55`
- Tailscale IP: `100.67.235.43` (authorized, online, and reporting `Running` on 2026-07-22; public SSH remains the deployment fallback)
- Public URL: `https://wtf.assistedeverything.com`
- Health URL: `https://wtf.assistedeverything.com/api/health`
- Coolify project/environment: `Becomin AI` / `production`
- Coolify resource name: `WTF`
- Resource UUID: `yfkmxp8bz6q7qq5y5es2us76`
- Coolify type: custom Docker Compose service
- Source mode: local-path custom Compose
- Local source repository: `/Users/tobowers/code/backblaze-hackathon`
- Source path on host: `/opt/wtf-hackathon`
- Deployment files: `Dockerfile`, `compose.yml`, `.dockerignore`, and `deploy/nginx.conf`

## Runtime

- `gateway-yfkmxp8bz6q7qq5y5es2us76`: Nginx same-origin gateway, bound to `127.0.0.1:3010`
- `web-yfkmxp8bz6q7qq5y5es2us76`: Vinext/React frontend on the internal Compose network at port `3000`
- `api-yfkmxp8bz6q7qq5y5es2us76`: FastAPI backend on the internal Compose network at port `8000`
- The gateway routes `/api/*` and `/generated/*` to FastAPI and all other requests to the web container.
- Cloudflare Tunnel: `coolify-box` (`35e086fb-83cf-473d-98c6-8c801dfb95b8`) routes `wtf.assistedeverything.com` to `http://127.0.0.1:3010`.
- DNS is a proxied CNAME to `35e086fb-83cf-473d-98c6-8c801dfb95b8.cfargotunnel.com`.
- Expected labels include `coolify.managed=true`, `coolify.type=service`, `coolify.resourceName=wtf`, and `coolify.serviceId=3`.

## Persistence

- Named volume: `yfkmxp8bz6q7qq5y5es2us76_wtf-stories`
- Mounted path in the API container: `/data/stories`
- The volume stores local story manifests, uploaded photos, generated plates, narration, and rendered videos used by `/api/stories/*` and `/generated/*`.
- Generated media and manifests are also copied to the private `wtf-hackathon` Backblaze B2 bucket for durable storage and provenance.
- Browser-facing media URLs intentionally use the same-origin `/generated/*` proxy because the B2 bucket is private. Story provenance preserves the B2 storage URL separately.
- Files outside the named volume are disposable across rebuilds.

## Environment

- Runtime secrets are stored in Coolify service environment variables; do not copy values into this reference.
- Configured variables include `OPENAI_API_KEY`, `GOOGLE_API_KEY`, `GEMINI_API_KEY`, `B2_KEY_ID`, `B2_APP_KEY`, `B2_BUCKET`, `B2_REGION`, `WTF_PUBLIC_BASE_URL`, `WTF_OPENAI_MODEL`, and `WTF_DEMO_MODE`.
- The B2 credentials belong to a restricted application key. The Backblaze master key is not deployed to Coolify.
- `WTF_PUBLIC_BASE_URL=https://wtf.assistedeverything.com`
- `WTF_OPENAI_MODEL=gpt-4.1-mini`
- Image inspection, subject verification, and generated-plate review default to `gemini-3.6-flash`.
- Google reconstruction plates default to `gemini-3.1-flash-image`.
- `WTF_DEMO_MODE=0`

## Update And Deploy Loop

Sync the working tree to the host without secrets, generated artifacts, dependency caches, or Git metadata:

```bash
rsync -az --delete \
  --exclude '.git' \
  --exclude '.env' \
  --exclude '.env.*' \
  --exclude '.generated' \
  --exclude '.venv' \
  --exclude 'videos' \
  --exclude 'node_modules' \
  --exclude 'dist' \
  /Users/tobowers/code/backblaze-hackathon/ \
  77.42.94.55:/opt/wtf-hackathon/
```

Then use the Coolify `WTF` service's Deploy/Restart action. Do not start a second unmanaged Compose stack from `/opt/wtf-hackathon`; Coolify owns the resource, labels, proxy registration, and named volume.

## Operations

- Inspect containers:

```bash
ssh -A 77.42.94.55 'sudo docker ps --format "{{.Names}}\t{{.Status}}\t{{.Ports}}" | grep yfkmxp8bz6q7qq5y5es2us76'
```

- Inspect mounts:

```bash
ssh -A 77.42.94.55 'sudo docker inspect api-yfkmxp8bz6q7qq5y5es2us76 --format "{{range .Mounts}}{{.Type}}\t{{.Name}}\t{{.Destination}}\n{{end}}"'
```

- Check the public application and pipeline dependencies:

```bash
curl -fsS https://wtf.assistedeverything.com/api/health
```

- Inspect API logs without printing environment variables:

```bash
ssh -A 77.42.94.55 'sudo docker logs --tail 200 api-yfkmxp8bz6q7qq5y5es2us76'
```

## Schedules And Backups

- Coolify scheduled tasks: none as of deployment.
- Coolify volume backup: none configured for `wtf-stories`.
- Backblaze B2 holds durable copies of generated media and story manifests, but this is not a complete Coolify volume backup. Configure a volume backup before treating the local story index/cache as fully recoverable.

## Verification Snapshot

- Deployed and verified: 2026-07-31 (judge-facing story curation)
- Health response: `{"ok":true,"genblaze":true,"storage":"backblaze-b2","ffmpeg":true}`
- Runtime SDKs: `genblaze-core 0.3.8`, `genblaze-openai 0.3.4`, `genblaze-google 0.3.4`, and `genblaze-s3 0.3.6`
- Google reconstruction plates use Genblaze's native `GeminiImageProvider`; OpenAI and Google chat calls and image-provider operations use a bounded four-attempt retry policy.
- Production validation: all eight backend tests passed inside the rebuilt API container. The 390×844 mobile browser check found no horizontal overflow, all five story images loaded, the MP4 reached `readyState=4`, both Share actions rendered, and browser diagnostics were empty.
- Restart verification: all three containers returned running/healthy and the generated story remained available from the named volume.
- Homepage judge path: the upload card links directly to the finished KAPLA story.
- Production story smoke: `d83fa6aad669`, “Kapla Wooden Building Blocks”
- Story URL: `https://wtf.assistedeverything.com/?story=d83fa6aad669`
- Current workflow: OpenAI + Google build a most-specific-to-broadest conceptual subject ladder, prefer a credible exact work/product/variant over a broader vote, widen only when source review requires it, and ask for user confirmation on genuine disagreement. The UI then reveals the first safe identification, verified facts, timeline, source titles, individual visual plates, and narration as each becomes available. It finally assembles the local FFmpeg video, persists live job events, and publishes every finished story to the public directory.
- Completed story pages offer standard native sharing from the header and story introduction, with a copy-link fallback when the Web Share API is unavailable.
- The public directory excludes legacy story `d47b30fce7a5` from its listing because its subject scope predates the specificity ladder. Its direct record remains available, preserving the durable story and provenance artifacts.
- Browser verification: the deployed homepage exposed the finished-story judge path and had no horizontal overflow at a 390×844 iPhone 12 viewport. The completed story showed both Share actions, the plain `Technical information` heading, its generated media, and no mobile horizontal overflow.

### Multi-provider production smoke

- Story: `a78951200c53`, “The Evolution of Armchairs”
- Public story: `https://wtf.assistedeverything.com/?story=a78951200c53`
- Public directory: `https://wtf.assistedeverything.com/stories`
- End-to-end runtime: 116 seconds
- Consensus: OpenAI identified a carved wooden armchair at 85%; Google identified the same subject at 90%.
- Verification: Google retained four of five research sources; the final script scored 100%.
- Media: four plates—two `gpt-image-1-mini`, two `gemini-2.5-flash-image`—all passed at 90% on their first AgentLoop evaluation.
- Provenance: nine public receipt rows, all with verified Genblaze manifests; rejected and retry attempts remain under the story's B2 run hierarchy when present.
- Video: 48.288 seconds, 1280×720, composed locally with FFmpeg from the source plus all four plates; generative-video model cost is $0.
- Browser: five images loaded at non-zero natural dimensions, video reached `readyState=4` with no media error, no horizontal overflow at the 1280px test viewport, and browser diagnostics were empty.
