# Backblaze Generative Media Hackathon — WTF Project Brief

_Last verified: July 28, 2026_

## Hackathon

**Backblaze Generative Media Hackathon: Build with Genblaze on B2**

- [Official hackathon page](https://backblaze-generative-media.devpost.com/)
- [Official rules](https://backblaze-generative-media.devpost.com/rules)
- **Submission deadline:** August 3, 2026 at 5:00 p.m. EDT
- **Format:** Online and public
- **Prize pool:** $10,000 cash
  - Grand Prize: $7,000
  - Second Place: $2,000
  - Third Place: $1,000

## Challenge Summary

Build a functional generative-media application using both:

1. **Genblaze**, Backblaze's Python SDK for orchestrating image, video, audio, chat, reasoning, and multimodal AI providers.
2. **Backblaze B2**, its S3-compatible object-storage service, for generated media, source assets, metadata, logs, manifests, and provenance records.

The project should solve a real user problem and demonstrate a credible path beyond a one-off prototype.

## Essential Rules

### Eligibility

- Entrants must be at least the legal age of majority where they live.
- Individuals, teams, and organizations can enter.
- Most countries are eligible, subject to the exclusions in the official rules.
- There is no purchase required to enter.

### Project requirements

- The application must use **both Backblaze B2 and Genblaze meaningfully**.
- It must run consistently and perform as shown in the submission.
- Existing projects are permitted, but B2 and Genblaze must have been added after the hackathon began, and the submission must explain the significant updates made during the competition.
- Entrants retain ownership of their project, subject to the promotional and judging licenses described in the rules.
- All media, trademarks, and other material must be owned by the entrant or used with appropriate permission.

### Required submission materials

- A working application URL that judges can access
- A public or judge-accessible private GitHub repository with setup instructions
- A list of all AI providers and models used
- An explanation of how B2 and Genblaze are used
- A public demonstration video under three minutes
- Clear test credentials and instructions if authentication is required

### Judging

Qualifying projects are scored equally across four categories:

1. **Real-World Utility** — Does it solve a practical problem for a clear audience?
2. **Production Readiness** — Is it reliable and useful beyond a simple demonstration?
3. **B2 Storage and Data Orchestration** — Is B2 essential to storing, organizing, serving, and tracing the media workflow?
4. **Use of Genblaze** — Does Genblaze meaningfully connect and orchestrate models, providers, and pipeline steps?

## Project Idea: WTF — What's This From?

### One-line pitch

> Take a picture of a landmark, historical object, vintage device, artwork, or museum exhibit and receive a verified, cinematic mini-documentary explaining what it is, where it came from, and why it matters.

### The problem

People encounter unfamiliar objects and places constantly, but conventional visual search returns a list of links. It does not turn discovery into an engaging, memorable story. Generic AI answers can also misidentify objects or invent historical details.

### The product

WTF transforms a photograph into a rich, sourced visual story page containing generated historical reconstruction plates, a timeline, interesting facts, citations, and generation provenance. A narrated 45–60 second explainer is available inside the page as an optional way to watch the story rather than the product's only or primary output.

The initial product should focus on:

- Landmarks
- Historical objects
- Vintage technology
- Artifacts and antiques
- Museum exhibits

WTF follows the most specific conceptual identity the photo can support. A readable book leads to that
exact title and author; a recognizable product can retain its brand, format, size, material, and
variant. It widens step by step only when visual evidence or reliable research cannot support the
narrower subject. This specificity never becomes a fabricated claim about the photographed physical
instance's owner, chain of custody, serial history, or factory journey.

### User experience

1. The user photographs or uploads an object.
2. Multiple vision models propose an identification and confidence score.
3. If the identification is uncertain, the user chooses among candidates or supplies more context.
4. A research agent gathers reputable sources and creates a fact packet.
5. A verification step rejects unsupported claims.
6. WTF immediately publishes the identification and first sourced facts as a progressive story preview.
7. Genblaze orchestrates historical reconstruction imagery and narration in parallel.
8. An evaluator checks the generated plates and retries weak or inconsistent outputs.
9. WTF progressively publishes the finished visual microsite, then adds the optional rendered mini-film.

## Technical Fit

### Genblaze

Genblaze coordinates a genuinely multimodal pipeline:

- Vision-based object identification
- Cross-model identification comparison
- Source-grounded research and fact extraction
- Script and storyboard generation
- Historical image or scene generation
- Map, timeline, narration, music, and caption generation
- Quality evaluation and automatic retries
- Final video assembly

### Backblaze B2

B2 acts as the durable media and provenance layer:

- Original uploaded photograph
- Identification candidates and confidence records
- Research packet and citations
- Script and storyboard versions
- Generated images, video scenes, narration, music, captions, and thumbnails
- Rejected and regenerated scene versions
- Finished video and share-page assets
- SHA-256 provenance manifests describing models, prompts, parameters, timestamps, and outputs

This makes B2 part of the product's trust and reproducibility model, rather than merely a place to upload the final video.

## Winning Differentiators

- **Verification before generation:** unsupported facts never reach the final script.
- **Visible uncertainty:** the application asks for confirmation instead of confidently misidentifying an object.
- **Traceable storytelling:** viewers can inspect sources and generation provenance.
- **Multi-provider resilience:** Genblaze can reroute or retry failed pipeline steps.
- **Production workflow:** users can edit, approve, regenerate, share, and revisit previous stories.
- **Memorable presentation:** the concept is immediately understandable and produces a visually compelling demonstration.

## Three-Minute Demo Story

1. Photograph an unusual vintage object.
2. Show two models initially disagreeing about its identity.
3. Resolve the disagreement using visual evidence and user confirmation.
4. Show the sourced fact packet and editable storyboard.
5. Reveal the polished visual story page, including generated reconstructions and the historical timeline.
6. Inspect the citations, uncertainty note, and provenance records stored in B2.
7. Optionally play the compact narrated explainer embedded inside the story.
8. Share the microsite with its durable media and manifests.

## Important Guardrails

- Do not claim that the application can reliably identify literally anything.
- Clearly label generated historical reconstructions.
- Require sufficient confidence or user confirmation before producing a story.
- Never invent the ownership history or personal provenance of a photographed object.
- Avoid recognizing people, license plates, private documents, or other sensitive information.
- Use entrant-owned or properly licensed material in the submission and demo.

## Recommended Positioning

**Name:** WTF — What's This From?

**Tagline:** _Snap it. Know its story._

**Core promise:** A verified mini-documentary from a single photograph.

**Primary audiences:** Curious travelers, museum visitors, educators, parents, collectors, and history enthusiasts.
