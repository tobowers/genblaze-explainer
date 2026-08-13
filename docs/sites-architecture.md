# WTF on ChatGPT Sites

WTF now runs as one ChatGPT Sites application. The browser, server routes, generation pipeline, story directory, and asset proxy are all deployed together; no Python process or Hetzner host is required.

## Request flow

1. The mobile browser prepares the camera image and posts it to `POST /api/stories` on the same origin.
2. A Sites server route uses OpenAI vision to identify the most specific defensible conceptual subject.
3. The route opens relevant Wikipedia references, writes the sourced story, and generates two historical reconstruction plates plus narration.
4. The source image, generated media, narration, and final `story.json` are written directly to the private Backblaze B2 bucket.
5. The completed story is returned to the browser. Its public page reads the JSON and media back through same-origin B2 proxy routes.
6. `GET /api/stories` builds the public directory from finished B2 story records.

## Runtime boundary

- **ChatGPT Sites:** Vinext UI, Worker-compatible TypeScript orchestration, API routes, mobile upload handling, story rendering, and public directory.
- **OpenAI:** visual identification, structured story generation, reconstruction images, and speech.
- **Backblaze B2:** durable source-of-truth storage for all published inputs, outputs, hashes, and story records.
- **The browser:** progressive status presentation and playback of the narrated visual story.

The former FastAPI, GenBlaze, FFmpeg, Docker Compose, Coolify, and Hetzner path remains in the repository as the hackathon implementation history, but it is not in the Sites production request path.

## Hosted settings

The Sites project needs these environment variables:

- `OPENAI_API_KEY` (secret)
- `WTF_OPENAI_MODEL` (currently `gpt-4.1-mini`)
- `B2_KEY_ID` (secret)
- `B2_APP_KEY` (secret; `B2_APPLICATION_KEY` is also accepted)
- `B2_BUCKET` (currently `wtf-hackathon`)

## Tradeoffs

The Sites version deliberately replaces server-rendered MP4 assembly with a narrated visual story. That removes Python and FFmpeg from production, shortens the architecture, and keeps the microsite as the primary product. Existing B2 stories that already contain an MP4 remain playable.
