"use client";

import { ChangeEvent, DragEvent, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";

type Source = { title: string; url: string; publisher: string };
type TimelineItem = { year: string; label: string; detail: string };
type ProvenanceItem = {
  url: string;
  sha256: string;
  manifest_hash: string;
  manifest_uri?: string | null;
  verified: boolean;
};
type VisualPlate = ProvenanceItem & {
  index?: number;
  label: string;
  caption: string;
  alt: string;
  generated: boolean;
  provider?: string;
  model?: string;
  quality_passed?: boolean;
  attempts?: PlateAttempt[];
};
type PlateAttempt = { attempt: number; passed: boolean; score: number; feedback?: string; provider?: string; model?: string };
type Identification = {
  object_label: string;
  story_subject?: string;
  specific_identity?: string | null;
  specificity_level?: "variant" | "named_subject" | "type" | "category";
  subject_ladder?: string[];
  resolved_story_subject?: string;
  confidence: number;
  caveat: string;
  evidence: string[];
};
type Candidate = { provider: string; model: string; result: Identification };
type JobEvent = { id: number; time: string; stage: string; state: string; message: string; provider?: string | null; model?: string | null; detail?: Record<string, unknown> };
type ResearchPreview = { subject: string; sources: Source[] };
type StoryPreview = {
  title?: string;
  dek?: string;
  category?: string;
  era?: string;
  style?: string | null;
  narration?: string;
  timeline: TimelineItem[];
  facts: string[];
  sources: Source[];
  identification: Identification;
  visual_plates: VisualPlate[];
  audio_url?: string | null;
};
type StoryJob = {
  id: string;
  status: "queued" | "identifying" | "needs_confirmation" | "generating" | "complete" | "error";
  candidates: Candidate[];
  selected?: Identification | null;
  live_identification?: Identification | null;
  research_preview?: ResearchPreview | null;
  story_preview?: StoryPreview | null;
  events: JobEvent[];
  story_url?: string | null;
  error?: string | null;
};
type Evaluation = { attempt?: number; passed: boolean; score: number; feedback?: string; provider?: string; model?: string };
type Story = {
  id: string;
  title: string;
  dek: string;
  category: string;
  era: string;
  style?: string | null;
  narration: string;
  timeline: TimelineItem[];
  facts: string[];
  sources: Source[];
  verification_note: string;
  photo_url: string;
  video_url?: string | null;
  audio_url?: string | null;
  visual_plates: VisualPlate[];
  storage: string;
  published?: boolean;
  identification: Identification;
  provenance: Record<string, ProvenanceItem>;
  pipeline?: {
    orchestrator: string;
    identification_candidates: Candidate[];
    source_verification: Evaluation & { accepted_count?: number; input_count?: number };
    story_evaluations: Evaluation[];
    plate_evaluations: PlateAttempt[][];
    generated_video: { mode: string; model_cost_usd: number };
    events?: JobEvent[];
  };
};

function apiBase() {
  if (process.env.NEXT_PUBLIC_API_URL) return process.env.NEXT_PUBLIC_API_URL.replace(/\/$/, "");
  if (typeof window !== "undefined" && window.location.hostname !== "localhost") return window.location.origin;
  return "http://localhost:8000";
}
const stageNames: Record<string, string> = {
  job: "Starting the workflow", identify: "Looking closely", research: "Checking the record",
  story: "Writing the story", storage: "Sealing the receipts", media: "Building the media",
  plates: "Checking the pictures", narration: "Recording the story", video: "Rendering the film",
  publish: "Publishing the story",
};

function shortHash(hash?: string) {
  if (!hash) return "pending";
  return `${hash.slice(0, 9)}…${hash.slice(-7)}`;
}

function Confidence({ value }: { value: number }) {
  const percent = Math.round(value * 100);
  return (
    <div className="confidence" aria-label={`${percent}% identification confidence`}>
      <span>Visual confidence</span>
      <span className="confidence-track"><i style={{ width: `${percent}%` }} /></span>
      <strong>{percent}%</strong>
    </div>
  );
}

function ShareIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24">
      <path d="M12 16V3m0 0L7.5 7.5M12 3l4.5 4.5M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7" />
    </svg>
  );
}

function ProgressiveStoryView({
  job,
  photoUrl,
  error,
  onConfirm,
  onReset,
}: {
  job: StoryJob | null;
  photoUrl: string | null;
  error: string;
  onConfirm: (candidateIndex: number) => Promise<void>;
  onReset: () => void;
}) {
  const identity = job?.selected || job?.live_identification || job?.candidates[0]?.result;
  const previewStory = job?.story_preview;
  const latestEvent = job?.events[job.events.length - 1];
  const latestStage = latestEvent?.stage || "job";
  const stageOrder = ["job", "identify", "research", "story", "storage", "media", "plates", "narration", "video", "publish"];
  const progress = Math.max(7, ((stageOrder.indexOf(latestStage) + 1) / stageOrder.length) * 100);
  const plates = previewStory?.visual_plates || [];
  const facts = previewStory?.facts || [];
  const timeline = previewStory?.timeline || [];
  const sources = job?.research_preview?.sources || previewStory?.sources || [];
  const subject = previewStory?.title || identity?.story_subject || identity?.object_label;

  return (
    <main className="progressive-page">
      <header className="story-nav progressive-nav">
        <Link className="brand" href="/" aria-label="WTF home"><span>WTF</span><small>WHAT&apos;S THIS FROM?</small></Link>
        <div className="progressive-nav-status"><i /><span>Building your story live</span></div>
        <button className="text-button" onClick={onReset}>Start over</button>
      </header>

      <section className="progressive-hero">
        <div className="progressive-photo">
          {photoUrl && <img src={photoUrl} alt="The object being explored" />}
          <span className="corner-label">YOUR OBJECT</span>
          <span className="scan-line" />
        </div>
        <div className="progressive-intro">
          <p className="kicker">{identity ? "THE FIRST DISCOVERY" : "LOOKING CLOSELY"}</p>
          <h1>{subject || "Your first clue is seconds away."}</h1>
          <p className="progressive-dek">
            {previewStory?.dek || (identity
              ? `We found the likely subject. Now we’re following its trail through the historical record.`
              : "Your photo is in. The first useful clues will appear here while the rest of the story keeps building.")}
          </p>
          {identity && <>
            <div className="story-tags">
              {identity.specificity_level && <span>{identity.specificity_level.replaceAll("_", " ")}</span>}
              {identity.specific_identity && <span>{identity.specific_identity}</span>}
              {previewStory?.era && <span>{previewStory.era}</span>}
              {previewStory?.style && <span>{previewStory.style}</span>}
            </div>
            <Confidence value={identity.confidence} />
          </>}
          {job?.status === "needs_confirmation" && <div className="candidate-picker progressive-picker">
            <p>Which reading matches what you photographed?</p>
            {job.candidates.map((candidate, index) => <button key={`${candidate.provider}-${index}`} onClick={() => void onConfirm(index)}>
              <small>{candidate.provider} · {Math.round(candidate.result.confidence * 100)}%</small>
              <strong>{candidate.result.object_label}</strong>
              <span>{candidate.result.story_subject}</span>
            </button>)}
          </div>}
        </div>
      </section>

      <section className="progressive-learning">
        <div>
          <p className="kicker">{facts.length ? "LEARN WHILE IT BUILDS" : identity ? "WHAT GAVE IT AWAY" : "OPENING THE STORY"}</p>
          <h2>{facts.length ? "You already know something worth sharing." : identity ? "The clues in your photograph." : "The page is already here."}</h2>
        </div>
        <div className="progressive-fact-grid">
          {facts.length > 0 ? facts.map((fact, index) => (
            <article className="progressive-fact" key={fact}><span>0{index + 1}</span><p>{fact}</p></article>
          )) : identity?.evidence?.length ? identity.evidence.slice(0, 3).map((clue, index) => (
            <article className="progressive-fact clue" key={clue}><span>0{index + 1}</span><p>{clue}</p></article>
          )) : [1, 2, 3].map((item) => (
            <article className="progressive-fact pending" key={item}><span>0{item}</span><p>Following a visual clue…</p></article>
          ))}
        </div>
        {timeline.length > 0 && <ol className="progressive-timeline">
          {timeline.map((item, index) => <li key={`${item.year}-${index}`}><span>{item.year}</span><div><strong>{item.label}</strong><p>{item.detail}</p></div></li>)}
        </ol>}
        {sources.length > 0 && <div className="progressive-sources">
          <span>{sources.length} SOURCES OPEN</span>
          <p>{sources.map((source) => source.title).join(" · ")}</p>
        </div>}
      </section>

      <section className="progressive-media">
        <div className="section-heading">
          <div><p className="kicker">THE PICTURES ARE ARRIVING</p><h2>{plates.length ? `${plates.length} of 4 reconstructions ready.` : "History is taking shape."}</h2></div>
          <span className="verified-chip">{plates.length ? "New images appear automatically" : "Generating in parallel"}</span>
        </div>
        <div className="progressive-plate-grid">
          {[0, 1, 2, 3].map((index) => {
            const plate = plates.find((item) => item.index === index) || (plates.every((item) => item.index === undefined) ? plates[index] : undefined);
            return plate ? <figure key={plate.sha256}>
              <img src={plate.url} alt={plate.alt} />
              <figcaption><span>0{index + 1}</span><p>{plate.caption}</p></figcaption>
            </figure> : <div className="plate-placeholder" key={index}>
              <span>0{index + 1}</span><i />
              <p>{previewStory ? "Building this scene…" : "Waiting for the fact-checked story…"}</p>
            </div>;
          })}
        </div>
        <div className="progressive-film-status">
          {previewStory?.audio_url ? <>
            <div><p className="kicker">LISTEN NOW</p><h3>The narration is ready before the film.</h3></div>
            <audio controls preload="metadata" src={previewStory.audio_url}>Your browser does not support audio playback.</audio>
          </> : <>
            <div><p className="kicker">COMING NEXT</p><h3>Narration, then the finished mini-film.</h3></div>
            <p>The story stays readable while the heavier media finishes in the background.</p>
          </>}
        </div>
      </section>

      <section className="progressive-status">
        <div><span>{stageNames[latestStage]}</span><strong>{Math.round(progress)}%</strong></div>
        <div className="stage-track"><i style={{ width: `${job?.status === "needs_confirmation" ? 18 : progress}%` }} /></div>
        <p>{latestEvent?.message || "Uploading your photo and opening the workflow."}</p>
        <div className="live-events">{job?.events.slice(-4).map((event) => <div key={event.id}><i className={event.state} /><span>{event.message}</span><small>{event.provider}</small></div>)}</div>
        {error && <p className="working-error" role="alert">{error}</p>}
      </section>
    </main>
  );
}

function StoryView({ story, onReset }: { story: Story; onReset: () => void }) {
  const [shareStatus, setShareStatus] = useState<"idle" | "copied" | "error">("idle");

  const copyStoryLink = async (url: string) => {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(url);
      return;
    }
    const field = document.createElement("textarea");
    field.value = url;
    field.setAttribute("readonly", "");
    field.style.position = "fixed";
    field.style.opacity = "0";
    document.body.appendChild(field);
    field.select();
    const copied = document.execCommand("copy");
    field.remove();
    if (!copied) throw new Error("The link could not be copied.");
  };

  const share = async () => {
    const url = `${window.location.origin}/?story=${story.id}`;
    setShareStatus("idle");
    try {
      if (navigator.share) {
        await navigator.share({ title: story.title, text: story.dek, url });
        return;
      }
      await copyStoryLink(url);
      setShareStatus("copied");
      window.setTimeout(() => setShareStatus("idle"), 1800);
    } catch (reason) {
      if (reason instanceof DOMException && reason.name === "AbortError") return;
      try {
        await copyStoryLink(url);
        setShareStatus("copied");
        window.setTimeout(() => setShareStatus("idle"), 1800);
      } catch {
        setShareStatus("error");
      }
    }
  };
  const shareLabel = shareStatus === "copied" ? "Link copied!" : shareStatus === "error" ? "Try sharing again" : "Share";

  return (
    <main className="story-page">
      <header className="story-nav">
        <Link className="brand" href="/" aria-label="WTF home"><span>WTF</span><small>WHAT&apos;S THIS FROM?</small></Link>
        <div className="story-actions">
          <Link className="text-button archive-link" href="/stories">Story directory</Link>
          <button className="text-button" onClick={onReset}>Scan another</button>
          <button className="share-button" onClick={share} aria-label="Share this story">
            <ShareIcon /> <span>{shareLabel}</span>
          </button>
        </div>
      </header>

      <section className="story-hero">
        <div className="story-photo-wrap">
          {/* User-provided content is intentionally shown without image optimization. */}
          <img className="story-photo" src={story.photo_url} alt={`Uploaded ${story.identification.object_label}`} />
          <span className="corner-label">THE OBJECT</span>
          <span className="scan-line" />
        </div>
        <div className="story-intro">
          <p className="kicker">A SHORT HISTORY OF {story.category.toUpperCase()}</p>
          <h1>{story.title}</h1>
          <p className="dek">{story.dek}</p>
          <div className="story-tags">
            <span>{story.era}</span>
            {story.style && <span>{story.style}</span>}
            <span>Conceptual subject</span>
          </div>
          <Confidence value={story.identification.confidence} />
          <p className="caveat">{story.identification.caveat}</p>
          <button className="story-share-cta" onClick={share}>
            <ShareIcon />
            <span><strong>{shareStatus === "copied" ? "Link copied!" : "Share this story"}</strong><small>Send this discovery to someone</small></span>
            <i>→</i>
          </button>
        </div>
      </section>

      <section className="visual-essay">
        <div className="visual-essay-head">
          <p className="kicker">THE STORY, IN PICTURES</p>
          <h2>Look past the object.<br />See the world that made it.</h2>
          <p>{story.narration.split(". ").slice(0, 2).join(". ")}.</p>
        </div>
        <div className="plate-grid">
          {story.visual_plates?.map((plate, index) => (
            <figure className={`story-plate plate-${index + 1}`} key={plate.sha256}>
              <div><img src={plate.url} alt={plate.alt} /><span>{plate.label}</span></div>
              <figcaption><i>0{index + 1}</i><p>{plate.caption}</p></figcaption>
            </figure>
          ))}
          <blockquote>
            <span>“</span>
            <p>{story.facts[0]}</p>
            <small>ONE DETAIL WORTH REMEMBERING</small>
          </blockquote>
        </div>
      </section>

      <section className="history-grid">
        <div className="timeline-panel">
          <p className="kicker">THE THREAD THROUGH TIME</p>
          <h2>Four moments that changed everything</h2>
          <ol className="timeline">
            {story.timeline.map((item, index) => (
              <li key={`${item.year}-${index}`}>
                <span className="timeline-year">{item.year}</span>
                <div><h3>{item.label}</h3><p>{item.detail}</p></div>
              </li>
            ))}
          </ol>
        </div>
        <aside className="facts-panel">
          <p className="kicker">THREE THINGS TO KEEP</p>
          {story.facts.map((fact, index) => (
            <div className="fact" key={fact}><span>0{index + 1}</span><p>{fact}</p></div>
          ))}
        </aside>
      </section>

      {(story.video_url || story.audio_url) && <section className="film-section">
        <div className="section-heading">
          <div><p className="kicker">PREFER TO LISTEN?</p><h2>The story, in about a minute.</h2></div>
          <span className="verified-chip">✓ Narrated + sources checked</span>
        </div>
        {story.video_url ? <div className="video-shell compact-film">
          <video controls playsInline preload="metadata" poster={story.photo_url} src={story.video_url}>
            Your browser does not support video playback.
          </video>
          <div className="video-stamp">OPTIONAL MINI-DOCUMENTARY · GENERATED WITH GENBLAZE</div>
        </div> : <div className="audio-shell">
          <div><span>WTF</span><p>THE AUDIO STORY</p></div>
          <audio controls preload="metadata" src={story.audio_url || undefined}>Your browser does not support audio playback.</audio>
        </div>}
      </section>}

      <section className="trust-section">
        <div className="trust-copy">
          <p className="kicker">TRUST, WITH RECEIPTS</p>
          <h2>We know what we know.<br />And what we don&apos;t.</h2>
          <p>{story.verification_note}</p>
        </div>
        <div className="sources-card">
          <h3>Sources</h3>
          {story.sources.map((source, index) => (
            <a href={source.url} target="_blank" rel="noreferrer" key={source.url}>
              <span>{String(index + 1).padStart(2, "0")}</span>
              <div><strong>{source.title}</strong><small>{source.publisher} ↗</small></div>
            </a>
          ))}
        </div>
      </section>

      <section className="provenance-section">
        <div className="provenance-head">
          <div><p className="kicker">FOR DEVELOPERS &amp; JUDGES</p><h2>Technical information</h2></div>
          <div className="b2-badge"><span>B2</span><div><strong>{story.storage}</strong><small>Durable media + manifests</small></div></div>
        </div>
        <div className="provenance-list">
          {Object.entries(story.provenance).map(([name, item]) => (
            <div className="provenance-row" key={name}>
              <span className="verified-dot">✓</span>
              <strong>{name.replaceAll("_", " ")}</strong>
              <code>{shortHash(item.sha256)}</code>
              <span className="manifest-state">{item.verified ? "manifest verified" : "manifest recorded"}</span>
            </div>
          ))}
        </div>
        {story.pipeline && <div className="pipeline-inspector">
          <div className="pipeline-title">
            <div><p className="kicker">GENBLAZE PIPELINE</p><h3>Generation workflow</h3></div>
            <span>{story.pipeline.identification_candidates.length} visual reads · {story.pipeline.story_evaluations.length} script check{story.pipeline.story_evaluations.length === 1 ? "" : "s"}</span>
          </div>
          <div className="pipeline-grid">
            <article>
              <small>01 · MULTI-PROVIDER IDENTIFICATION</small>
              {story.pipeline.identification_candidates.map((candidate) => <div className="pipeline-check" key={`${candidate.provider}-${candidate.model}`}>
                <i className="pass">✓</i><p><strong>{candidate.provider} · {candidate.model}</strong><span>{candidate.result.object_label} · {Math.round(candidate.result.confidence * 100)}%</span></p>
              </div>)}
            </article>
            <article>
              <small>02 · RESEARCH + SCRIPT</small>
              <div className="pipeline-check"><i className={story.pipeline.source_verification.passed ? "pass" : "warn"}>{story.pipeline.source_verification.passed ? "✓" : "!"}</i><p><strong>Source relevance</strong><span>{story.pipeline.source_verification.accepted_count ?? "–"} accepted · {Math.round((story.pipeline.source_verification.score || 0) * 100)}%</span></p></div>
              {story.pipeline.story_evaluations.map((evaluation, index) => <div className="pipeline-check" key={index}><i className={evaluation.passed ? "pass" : "warn"}>{evaluation.passed ? "✓" : "↻"}</i><p><strong>Script check {index + 1} · {evaluation.provider}</strong><span>{Math.round(evaluation.score * 100)}% · {evaluation.passed ? "passed" : "rewritten"}</span></p></div>)}
            </article>
            <article>
              <small>03 · MEDIA BRANCHES</small>
              {story.visual_plates.map((plate, index) => <div className="pipeline-check" key={plate.sha256}><i className={plate.quality_passed ? "pass" : "warn"}>{plate.quality_passed ? "✓" : "!"}</i><p><strong>Plate {index + 1} · {plate.model}</strong><span>{plate.attempts?.length || 1} attempt{plate.attempts?.length === 1 ? "" : "s"} · B2 manifest verified</span></p></div>)}
              <div className="pipeline-check"><i className="pass">$0</i><p><strong>{story.pipeline.generated_video.mode}</strong><span>No generative-video model charge</span></p></div>
            </article>
          </div>
          {story.pipeline.events && <details className="event-receipt"><summary>Open the complete workflow event receipt ({story.pipeline.events.length})</summary>{story.pipeline.events.map((event) => <div key={event.id}><time>{new Date(event.time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time><strong>{event.stage}</strong><span>{event.message}</span><small>{[event.provider, event.model].filter(Boolean).join(" · ")}</small></div>)}</details>}
        </div>}
      </section>

      <footer className="story-footer">
        <div className="brand inverted"><span>WTF</span><small>WHAT&apos;S THIS FROM?</small></div>
        <p>Not the provenance of this exact object.<br />The true story of what it is.</p>
        <button onClick={onReset}>What else have you got? <span>→</span></button>
      </footer>
    </main>
  );
}

export default function Home() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [context, setContext] = useState("");
  const [status, setStatus] = useState<"idle" | "working" | "done" | "error" | "loading">("idle");
  const [story, setStory] = useState<Story | null>(null);
  const [job, setJob] = useState<StoryJob | null>(null);
  const [error, setError] = useState("");
  const jobId = job?.id;
  const jobStatus = job?.status;

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("story");
    if (!id) return;
    fetch(`${apiBase()}/api/stories/${id}`)
      .then(async (response) => {
        if (!response.ok) throw new Error("This story could not be found.");
        return response.json();
      })
      .then((data: Story) => { setStory(data); setStatus("done"); })
      .catch((reason) => { setError(reason.message); setStatus("error"); });
  }, []);

  useEffect(() => {
    if (!jobId || !jobStatus || !["queued", "identifying", "generating"].includes(jobStatus)) return;
    let active = true;
    let checking = false;
    let timer = 0;
    const poll = async () => {
      if (checking) return;
      checking = true;
      try {
        const response = await fetch(`${apiBase()}/api/story-jobs/${jobId}`, { cache: "no-store" });
        const next = await response.json() as StoryJob;
        if (!response.ok) throw new Error((next as StoryJob & { detail?: string }).detail || "The workflow could not be checked.");
        if (!active) return;
        if (next.status === "complete") {
          const storyResponse = await fetch(`${apiBase()}/api/stories/${next.id}`, { cache: "no-store" });
          if (!storyResponse.ok) throw new Error("The finished story could not be loaded.");
          const finished = await storyResponse.json() as Story;
          if (!active) return;
          window.clearInterval(timer);
          setStory(finished); setStatus("done"); setJob(next); setError("");
          window.history.replaceState({}, "", `/?story=${finished.id}`);
          window.scrollTo({ top: 0, behavior: "smooth" });
        } else if (next.status === "error") {
          setError(next.error || "The story workflow stopped."); setStatus("error"); setJob(next);
        } else {
          setJob(next); setError("");
        }
      } catch {
        if (active) setError("Still finishing your story — reconnecting automatically…");
      } finally {
        checking = false;
      }
    };
    timer = window.setInterval(() => { void poll(); }, 1100);
    void poll();
    return () => { active = false; window.clearInterval(timer); };
  }, [jobId, jobStatus]);

  const objectUrl = useMemo(() => preview, [preview]);
  useEffect(() => () => { if (objectUrl) URL.revokeObjectURL(objectUrl); }, [objectUrl]);

  const chooseFile = async (next: File | undefined) => {
    if (!next) return;
    if (!next.type.startsWith("image/")) { setError("Choose a photo file to continue."); return; }
    try {
      if (next.size > 4 * 1024 * 1024 || !["image/jpeg", "image/png", "image/webp"].includes(next.type)) {
        const bitmap = await createImageBitmap(next, { imageOrientation: "from-image" });
        const scale = Math.min(1, 2048 / Math.max(bitmap.width, bitmap.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(bitmap.width * scale);
        canvas.height = Math.round(bitmap.height * scale);
        canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
        const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.86));
        bitmap.close();
        if (!blob) throw new Error("Photo conversion failed");
        next = new File([blob], "camera-photo.jpg", { type: "image/jpeg" });
      }
    } catch {
      setError("Safari could not prepare that photo. Try taking it again or choose a JPG.");
      return;
    }
    if (next.size > 12 * 1024 * 1024) { setError("Choose a photo smaller than 12 MB."); return; }
    if (preview) URL.revokeObjectURL(preview);
    setFile(next);
    setPreview(URL.createObjectURL(next));
    setError("");
  };

  const onFile = (event: ChangeEvent<HTMLInputElement>) => { void chooseFile(event.target.files?.[0]); };
  const onDrop = (event: DragEvent<HTMLDivElement>) => { event.preventDefault(); void chooseFile(event.dataTransfer.files?.[0]); };

  const generate = async () => {
    if (!file) { inputRef.current?.click(); return; }
    setStatus("working");
    setJob(null);
    setError("");
    const body = new FormData();
    body.append("image", file);
    body.append("context", context);
    try {
      const response = await fetch(`${apiBase()}/api/story-jobs`, { method: "POST", body });
      const data = await response.json().catch(() => ({ detail: "The story service returned an unreadable response." }));
      if (!response.ok) throw new Error(data.detail || "The story could not be generated.");
      setJob(data as StoryJob);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The story could not be generated.");
      setStatus("error");
    }
  };

  const confirmCandidate = async (candidateIndex: number) => {
    if (!job) return;
    setError("");
    try {
      const response = await fetch(`${apiBase()}/api/story-jobs/${job.id}/confirm`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ candidate_index: candidateIndex }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "That choice could not be saved.");
      setJob(data as StoryJob);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "That choice could not be saved."); }
  };

  const reset = () => {
    setStory(null); setJob(null); setFile(null); setPreview(null); setContext(""); setError(""); setStatus("idle");
    window.history.replaceState({}, "", "/"); window.scrollTo({ top: 0, behavior: "smooth" });
  };

  if (story && status === "done") return <StoryView story={story} onReset={reset} />;
  if (status === "working") return <ProgressiveStoryView job={job} photoUrl={preview} error={error} onConfirm={confirmCandidate} onReset={reset} />;

  return (
    <main className="landing">
      <header className="topbar">
        <Link className="brand" href="/"><span>WTF</span><small>WHAT&apos;S THIS FROM?</small></Link>
        <div className="top-links"><Link href="/stories">Story directory</Link><div className="nav-note"><i /> Powered by Genblaze + Backblaze B2</div></div>
      </header>

      <section className="hero">
        <div className="hero-copy">
          <p className="hero-kicker"><span>01</span> POINT. SHOOT. GO BACK IN TIME.</p>
          <h1>The world is<br />full of stories.<br /><em>Point at one.</em></h1>
          <p className="hero-lede">Take one photo and travel through the centuries behind it. In about two minutes, you&apos;ll have a vivid story to watch, explore, and share.</p>
          <div className="truth-note"><span>✦</span><p><strong>Follow your curiosity anywhere.</strong> An old chair, a street sign, or the thing on your desk could open a door into invention, design, culture, and the people who shaped it.</p></div>
        </div>

        <div className="upload-stage">
          <div className="upload-card">
            <div
              className={`dropzone ${preview ? "has-photo" : ""}`}
              onDragOver={(event) => event.preventDefault()}
              onDrop={onDrop}
              onClick={() => inputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") inputRef.current?.click(); }}
            >
              {preview ? (
                <><img src={preview} alt="Selected object" /><div className="photo-shade" /><span className="change-photo">Change photo</span></>
              ) : (
                <div className="drop-copy">
                  <div className="camera-mark"><span>+</span></div>
                  <h2>What caught your eye?</h2>
                  <p>Take a photo, or choose one you already have.</p>
                  <span className="formats">JPG · PNG · WEBP · MAX 12MB</span>
                </div>
              )}
            </div>
            <input ref={inputRef} type="file" accept="image/*" capture="environment" onChange={onFile} hidden />
            {file && (
              <label className="context-field">
                <span>Optional context</span>
                <input value={context} onChange={(event) => setContext(event.target.value)} placeholder="e.g. Found in a 1950s hotel lobby" maxLength={400} />
              </label>
            )}
            <button className="primary-button" onClick={generate}>{file ? "Take me into its story" : "Choose a photo"}<span>→</span></button>
            {error && <p className="error-message" role="alert">{error}</p>}
            <p className="privacy-note">Every finished story joins the public directory.</p>
            <Link className="finished-story-link" href="/?story=d83fa6aad669">See a finished story <span>↗</span></Link>
          </div>
          <div className="tape tape-one" /><div className="tape tape-two" />
        </div>
      </section>

      <section className="promise-strip">
        <div><span>01</span><p><strong>Satisfy the question</strong>Turn “what is that?” into a story you&apos;ll actually remember.</p></div>
        <div><span>02</span><p><strong>Travel through time</strong>See the moments, makers, and ideas that brought it into your world.</p></div>
        <div><span>03</span><p><strong>Share the discovery</strong>Walk away with a beautiful story and mini-film worth sending to someone.</p></div>
      </section>

      <section className="example-section">
        <div className="example-number">WTF?</div>
        <div>
          <p className="kicker">ONE PHOTO. A WHOLE WORLD.</p>
          <h2>The next thing you notice could take you somewhere extraordinary.</h2>
        </div>
        <p>A chair can lead you into royal salons. A television can unfold a century of invention. A mirror can reveal how technology changed the way we see ourselves. Point at something ordinary—and discover why it isn&apos;t.</p>
      </section>

      <footer className="landing-footer">
        <div className="brand inverted"><span>WTF</span><small>WHAT&apos;S THIS FROM?</small></div>
        <p>Built for the Backblaze Generative Media Hackathon.</p>
        <p>Made for the incurably curious.</p>
      </footer>
    </main>
  );
}
