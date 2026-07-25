"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

type StorySummary = {
  id: string; title: string; dek: string; category: string; era: string; style?: string | null;
  created_at?: string; photo_url: string; plate_url: string; confidence: number;
};

function apiBase() {
  if (process.env.NEXT_PUBLIC_API_URL) return process.env.NEXT_PUBLIC_API_URL.replace(/\/$/, "");
  if (typeof window !== "undefined" && window.location.hostname !== "localhost") return window.location.origin;
  return "http://localhost:8000";
}

export default function StoryDirectory() {
  const [stories, setStories] = useState<StorySummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(`${apiBase()}/api/stories`, { cache: "no-store" })
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "The directory could not be loaded.");
        return data as { stories: StorySummary[] };
      })
      .then((data) => setStories(data.stories))
      .catch((reason) => setError(reason instanceof Error ? reason.message : "The directory could not be loaded."))
      .finally(() => setLoading(false));
  }, []);

  return <main className="directory-page">
    <header className="story-nav">
      <Link className="brand" href="/"><span>WTF</span><small>WHAT&apos;S THIS FROM?</small></Link>
      <Link className="share-button directory-cta" href="/">Scan something</Link>
    </header>
    <section className="directory-hero">
      <p className="kicker">THE PUBLIC CABINET</p>
      <h1>Stories hiding<br />in plain sight.</h1>
      <p>Every entry began with somebody pointing a camera at an ordinary thing. Every finished discovery lands here for everyone to explore.</p>
    </section>
    <section className="directory-grid" aria-live="polite">
      {loading && <p className="directory-state">Opening the cabinet…</p>}
      {error && <p className="directory-state error-message">{error}</p>}
      {!loading && !error && stories.length === 0 && <div className="empty-directory"><span>00</span><h2>The shelves are ready.</h2><p>Scan the first object and its finished story will appear here automatically.</p><Link href="/">Scan the first object →</Link></div>}
      {stories.map((story, index) => <Link className="directory-card" href={`/?story=${story.id}`} key={story.id}>
        <div className="directory-image"><img src={story.plate_url || story.photo_url} alt="" /><span>{String(index + 1).padStart(2, "0")}</span></div>
        <div className="directory-copy"><small>{story.category} · {story.era}</small><h2>{story.title}</h2><p>{story.dek}</p><footer><span>{Math.round(story.confidence * 100)}% visual confidence</span><b>READ →</b></footer></div>
      </Link>)}
    </section>
  </main>;
}
