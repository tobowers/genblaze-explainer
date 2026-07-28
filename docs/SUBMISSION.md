# WTF — Hackathon Submission Package

Use this document as the source of truth when completing the Devpost entry.

## Submission links

- **App:** https://wtf.assistedeverything.com
- **Finished example:** https://wtf.assistedeverything.com/?story=a78951200c53
- **Public story directory:** https://wtf.assistedeverything.com/stories
- **Source:** https://github.com/tobowers/genblaze-explainer
- **Devpost draft:** https://devpost.com/software/wtf-what-s-this-from
- **Demo video:** _Add the public YouTube or Vimeo URL after the final render is approved and uploaded._

## Name

**WTF — What's This From?**

## Tagline

Take one photo and turn the ordinary thing in front of you into a beautiful, source-checked visual history you can explore, keep, and share.

## Short pitch

WTF turns a photo of an object or place into a source-checked visual history microsite. It identifies the most specific conceptual subject the image can support, researches its history, generates labeled historical reconstructions, publishes a timeline and memorable facts, and optionally renders a narrated mini-film. Every source asset, generated artifact, research receipt, and provenance manifest is durably stored through Genblaze on Backblaze B2.

## What we built

The world is full of objects whose stories are invisible at a glance. A carved chair can lead into centuries of craftsmanship, status, ergonomics, and industrial design. A television can unfold the history of broadcast technology. A readable book should lead to that exact title—not to the physical dimensions of “a book.”

WTF gives that moment of curiosity somewhere rewarding to go.

Take or upload one photo. WTF uses two independent vision reads to find the narrowest conceptual subject the evidence supports. If they agree, the experience moves immediately into research. If they disagree, the user chooses the right subject before the expensive media work begins.

Useful information appears progressively. The identification and first sourced facts arrive first. Generated historical plates, narration, and the optional film join the page as they finish. The primary result is a polished, shareable microsite with:

- a clear subject and visual story;
- labeled generated historical reconstructions;
- a timeline and memorable facts;
- linked research sources;
- an optional narrated mini-film;
- native sharing and a permanent public URL; and
- technical information containing model receipts, SHA-256 hashes, and manifest verification.

Every finished story also joins a public directory, so one person's question can become somebody else's next discovery.

## How we used Genblaze

Genblaze is the orchestration layer for the entire multimodal workflow—not a wrapper around a single model call.

1. WTF asks OpenAI and Google for independent visual identifications and builds a specificity ladder from the exact supported subject toward broader fallbacks.
2. Genblaze chat steps research the selected subject, assemble a sourced fact packet, write the story, and evaluate the result.
3. Four historical-reconstruction branches run in parallel across OpenAI and Google image providers.
4. A Genblaze `AgentLoop` plus callable evaluator scores each plate and automatically retries weak results.
5. OpenAI TTS generates narration through a Genblaze audio pipeline while the image branches run.
6. Genblaze pipelines ingest the original, verification record, plates, narration, finished video, and final story record.
7. Each pipeline emits a canonical manifest, content hash, storage URI, and verification result shown on the public story page.

This makes model selection, parallelism, evaluation, retries, multimodal outputs, and provenance part of one inspectable workflow.

## How we used Backblaze B2

Backblaze B2 is WTF's durable memory and delivery layer.

For each story, the application stores:

- the original uploaded photo;
- the research and identification verification packet;
- every accepted generated reconstruction;
- narration audio;
- the rendered MP4;
- the public story JSON record; and
- Genblaze manifests containing hashes, model metadata, timestamps, and storage handles.

Artifacts are ingested through Genblaze's `ObjectStorageSink` backed by `S3StorageBackend.for_backblaze`, using hierarchical keys beneath the `wtf/` prefix and the story ID as tenant scope. The app keeps the B2 bucket private, serves browser-safe public routes through the application, and exposes SHA-256 hashes plus manifest verification on each story page.

B2 is therefore essential to persistence, public delivery, recovery, and traceability. It is not merely a final-video upload destination.

## Providers and models

| Provider | Model or tool | Role |
| --- | --- | --- |
| Google | `gemini-3.6-flash` | Independent image inspection and subject identification |
| OpenAI | `gpt-4.1-mini` | Independent identification, research, story generation, and evaluation |
| Google | `gemini-3.1-flash-image` | Historical reconstruction image branches |
| OpenAI | `gpt-image-1-mini` | Historical reconstruction image branches |
| OpenAI | `tts-1-hd` with the `nova` voice | Narration |
| Local | FFmpeg | Deterministic motion, captions, and MP4 assembly with no generative-video charge |

## Devpost form answers

### 27756 — App URL

https://wtf.assistedeverything.com

### 27757 — GitHub Repo URL

https://github.com/tobowers/genblaze-explainer

### 27760 — Providers and models

Google `gemini-3.6-flash` for independent image inspection; OpenAI `gpt-4.1-mini` for independent identification, research, story generation, and evaluation; Google `gemini-3.1-flash-image` and OpenAI `gpt-image-1-mini` for parallel historical-reconstruction branches; OpenAI `tts-1-hd` with the `nova` voice for narration; and local FFmpeg for deterministic motion, captions, and MP4 assembly without a generative-video charge.

### 27761 — B2 and Genblaze usage

Genblaze orchestrates the complete multimodal workflow: two-provider visual identification, specificity selection, research and story evaluation, four parallel image branches, AgentLoop evaluation and retries, TTS narration, artifact ingestion, and canonical provenance manifests. Backblaze B2 is the durable memory and delivery layer for the original photo, research-verification packet, accepted reconstruction plates, narration, rendered video, final story record, and their manifests. Artifacts are ingested through Genblaze's `ObjectStorageSink` with `S3StorageBackend.for_backblaze`, organized hierarchically beneath the `wtf/` prefix and story tenant ID. The public microsite exposes browser-safe application URLs while its Technical information section shows SHA-256 hashes, model receipts, storage handles, and manifest verification.

## Why it deserves to win

### Real-World Utility

WTF replaces the dead end of a visual-search link list with a memorable learning experience. It is useful for travelers, museum visitors, educators, parents, collectors, and anyone who notices an unfamiliar object and wants the story behind it.

### Production Readiness

The product is live and mobile-ready. It supports persistent asynchronous jobs, progressive publishing, refresh-safe recovery, model disagreement confirmation, evaluator retries, provider fallbacks, a public directory, native sharing, private durable storage, and explicit failure states. The public repository includes setup and deployment documentation.

### B2 Storage and Data Orchestration

B2 durably stores the input, intermediate verification data, every accepted media artifact, final outputs, and canonical manifests. The storage record drives public delivery and the technical receipt visible on the story page.

### Use of Genblaze

Genblaze coordinates two providers and four modalities across identification, research, image generation, evaluation/retries, narration, ingestion, and provenance. Its pipelines and manifests are visible parts of the user-facing result.

## Three-minute demo structure

The prepared demo is approximately 2 minutes 30 seconds:

1. **Human hook:** ordinary surroundings are full of discoverable stories.
2. **Immediate value:** upload one photo and see identification plus sourced facts first.
3. **Finished result:** tour the armchair visual essay, timeline, facts, and optional film.
4. **Keep and share:** show the native share action and public directory.
5. **Genblaze:** show multi-provider orchestration, parallel branches, evaluation, and retries.
6. **B2:** show the durable artifact ledger, hashes, manifests, and public delivery.
7. **Readiness:** show the live mobile product, persistent jobs, directory, and public source.
8. **Close:** `wtf.assistedeverything.com` — “Snap it. Know its story.”

## Judge test path

The fastest no-cost review is:

1. Open the finished armchair story.
2. Scroll through the generated plates, timeline, and facts.
3. Use the Share button.
4. Open Sources and Technical information.
5. Inspect the Genblaze pipeline and B2-backed artifact receipts.
6. Browse the public story directory.

To exercise the full pipeline, upload a clear photo of an object with distinguishing visual details. New stories generally complete in about two minutes, with useful facts appearing before all media has finished.

## Final submission checklist

- [x] Public production app
- [x] Public GitHub repository
- [x] README with local setup and environment variables
- [x] Finished example story
- [x] Public story directory
- [x] Native share action
- [x] Providers and models documented
- [x] Genblaze usage documented
- [x] B2 usage documented
- [x] Demo script and HyperFrames source prepared
- [ ] Final demo MP4 approved
- [ ] Demo uploaded publicly to YouTube or Vimeo
- [ ] Public demo URL added above and to Devpost
- [x] Devpost draft created with thumbnail, links, and core write-up
- [ ] Final Devpost submission reviewed and submitted
