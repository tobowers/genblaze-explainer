from __future__ import annotations

import base64
import hashlib
import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import textwrap
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

ROOT = Path(__file__).resolve().parents[2]
GENERATED = Path(os.getenv("WTF_GENERATED_DIR", ROOT / ".generated" / "stories"))
GENERATED.mkdir(parents=True, exist_ok=True)
PUBLIC_BASE_URL = os.getenv("WTF_PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")
MAX_UPLOAD_BYTES = 12 * 1024 * 1024
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
JOB_LOCK = threading.RLock()
JOBS: dict[str, dict[str, Any]] = {}
GEMINI_INSPECTION_MODEL = os.getenv("WTF_GEMINI_MODEL", "gemini-3.6-flash")
GEMINI_IMAGE_MODEL = os.getenv("WTF_GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")

app = FastAPI(title="WTF — What's This From?", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
app.mount("/generated", StaticFiles(directory=GENERATED), name="generated")


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temp.replace(path)


def _job_path(story_id: str) -> Path:
    return GENERATED / story_id / "job.json"


def _persist_job(job: dict[str, Any]) -> None:
    _atomic_json(_job_path(job["id"]), job)


def get_job(story_id: str) -> dict[str, Any] | None:
    with JOB_LOCK:
        if story_id in JOBS:
            return JOBS[story_id]
        path = _job_path(story_id)
        if path.exists():
            job = json.loads(path.read_text(encoding="utf-8"))
            JOBS[story_id] = job
            return job
    return None


def update_job(story_id: str, **changes: Any) -> dict[str, Any]:
    with JOB_LOCK:
        job = get_job(story_id)
        if not job:
            raise KeyError(story_id)
        job.update(changes)
        job["updated_at"] = now_iso()
        _persist_job(job)
        return job


def emit_job_event(
    story_id: str,
    stage: str,
    state: str,
    message: str,
    *,
    provider: str | None = None,
    model: str | None = None,
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with JOB_LOCK:
        job = get_job(story_id)
        if not job:
            raise KeyError(story_id)
        event = {
            "id": len(job["events"]) + 1,
            "time": now_iso(),
            "stage": stage,
            "state": state,
            "message": message,
            "provider": provider,
            "model": model,
            "detail": detail or {},
        }
        job["events"].append(event)
        job["updated_at"] = event["time"]
        _persist_job(job)
        return event


def public_job(job: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in job.items()
        if key not in {"source_path", "filename", "media_type", "context"}
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def public_url(path: Path) -> str:
    return f"{PUBLIC_BASE_URL}/generated/{path.relative_to(GENERATED).as_posix()}"


def json_from_model(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.S)
    return json.loads(text)


def genblaze_chat(*, messages: list[dict[str, Any]], system: str) -> dict[str, Any]:
    try:
        from genblaze_openai import chat
    except ImportError as exc:
        raise RuntimeError("Genblaze is not installed. Run pip install -r backend/requirements.txt") from exc

    response = chat(
        os.getenv("WTF_OPENAI_MODEL", "gpt-4.1-mini"),
        messages=messages,
        system=system,
        response_format={"type": "json_object"},
        temperature=0.25,
        max_tokens=2800,
    )
    return json_from_model(response.text)


def identification_prompt(context: str) -> str:
    prompt = """
Analyze this photo for a history explainer. Identify the most specific conceptual subject that the
visible evidence supports. Conceptual identity is different from the personal provenance of this
one physical instance: we may be able to identify an exact book title, artwork, landmark, product,
brand, model, package size, material, edition, or design variant without knowing this particular
copy's owner, factory journey, or chain of custody.

Build a specificity ladder from most specific to broadest, and choose the first defensible rung:
- A readable book cover becomes that exact title and author, not "the history of books." A book-club,
  retailer, award, or edition badge is supporting context unless it is genuinely the main subject.
- A branded package can become the visible brand + product + size/material/variant (for example,
  "6 fl oz Coca-Cola steel can"), then "Coca-Cola can," then "soft-drink cans," then "packaging."
- A recognizable artwork, building, vehicle, device, or place should retain its exact name/model when
  supported; zoom out only when the evidence or available research cannot support that rung.

Never invent unreadable text, ownership, origin, serial history, or the manufacturing journey of the
exact physical instance. Reject faces, license plates, private documents, and sensitive material.

Return JSON only with: object_label, story_subject, specific_identity (string or null), style
(string or null), approximate_era (string or null), specificity_level ("variant", "named_subject",
"type", or "category"), subject_ladder (2–5 strings, most specific first), scope_reason (one short
sentence), confidence (0..1), evidence (array of short visual clues), caveat (one honest sentence),
safety ("ok" or "reject"), safety_reason (string or null), and search_queries (3 concise encyclopedia
queries ordered from the chosen subject toward useful context). story_subject must equal the first
subject_ladder entry. Zooming out is a fallback, never the default.
""".strip()
    if context.strip():
        prompt += f"\n\nUser context: {context.strip()[:400]}"
    return prompt


def normalize_identification(result: dict[str, Any]) -> dict[str, Any]:
    safety = result.get("safety", "ok")
    if isinstance(safety, bool):
        safety = "ok" if safety else "reject"
    result["safety"] = safety if safety in {"ok", "reject"} else "ok"
    result["confidence"] = max(0.0, min(1.0, float(result.get("confidence") or 0)))
    result["evidence"] = [str(item)[:220] for item in (result.get("evidence") or [])[:5]]
    for key in ("object_label", "story_subject", "caveat", "scope_reason"):
        result[key] = str(result.get(key) or "Unknown object")[:400]
    for key in ("specific_identity", "style", "approximate_era", "safety_reason"):
        value = result.get(key)
        result[key] = str(value)[:300] if value else None
    level = str(result.get("specificity_level") or "category")
    result["specificity_level"] = level if level in {"variant", "named_subject", "type", "category"} else "category"
    ladder: list[str] = []
    raw_ladder = result.get("subject_ladder") or []
    if not isinstance(raw_ladder, list):
        raw_ladder = [raw_ladder]
    for item in [result["story_subject"], *raw_ladder]:
        subject = str(item).strip()[:300]
        if subject and subject.casefold() not in {existing.casefold() for existing in ladder}:
            ladder.append(subject)
    result["subject_ladder"] = ladder[:5] or [result["story_subject"]]
    result["story_subject"] = result["subject_ladder"][0]
    raw_queries = result.get("search_queries") or []
    if not isinstance(raw_queries, list):
        raw_queries = [raw_queries]
    result["search_queries"] = [
        str(item)[:120] for item in raw_queries[:3]
    ] or result["subject_ladder"][:3]
    return result


def identify_photo(image_bytes: bytes, media_type: str, context: str) -> dict[str, Any]:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    prompt = identification_prompt(context)
    return genblaze_chat(
        system="You are a careful visual historian. Preserve the most specific defensible conceptual identity; distinguish it from unknowable physical-instance provenance.",
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{encoded}"}},
                ],
            }
        ],
    )


def identify_photo_google(image_bytes: bytes, media_type: str, context: str) -> dict[str, Any]:
    """Independent Gemini vision vote; later Genblaze steps reconcile and persist it."""
    from google import genai
    from google.genai import types

    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("No Gemini API key configured")
    model = GEMINI_INSPECTION_MODEL
    client = genai.Client(api_key=key)
    try:
        response = client.models.generate_content(
            model=model,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=media_type),
                identification_prompt(context),
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                max_output_tokens=4000,
            ),
        )
        return normalize_identification(json_from_model(response.text or "{}"))
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            close()


STOP_WORDS = {
    "a", "an", "and", "history", "of", "the", "this", "object", "place", "story",
}


def subject_terms(identification: dict[str, Any]) -> set[str]:
    text = " ".join(
        str(value or "")
        for value in (
            identification.get("object_label"),
            identification.get("story_subject"),
            identification.get("specific_identity"),
        )
    )
    return {
        word
        for word in re.findall(r"[a-z0-9]+", text.lower())
        if len(word) > 2 and word not in STOP_WORDS
    }


def identifications_agree(left: dict[str, Any], right: dict[str, Any]) -> bool:
    a, b = subject_terms(left), subject_terms(right)
    if not a or not b:
        return False
    overlap = len(a & b) / max(1, min(len(a), len(b)))
    return overlap >= 0.5


SPECIFICITY_RANK = {"category": 1, "type": 2, "named_subject": 3, "variant": 4}


def choose_most_specific_candidate(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    credible = [
        item for item in candidates if float(item["result"].get("confidence") or 0) >= 0.65
    ]
    pool = credible or candidates
    return max(
        pool,
        key=lambda item: (
            SPECIFICITY_RANK.get(str(item["result"].get("specificity_level")), 1),
            float(item["result"].get("confidence") or 0),
        ),
    )["result"]


def identify_with_consensus(
    image_bytes: bytes,
    media_type: str,
    context: str,
    story_id: str | None = None,
) -> dict[str, Any]:
    tasks: dict[Any, tuple[str, str]] = {}
    candidates: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="wtf-identify") as pool:
        if story_id:
            emit_job_event(story_id, "identify", "started", "OpenAI and Gemini are examining the same visual evidence in parallel.")
        tasks[pool.submit(identify_photo, image_bytes, media_type, context)] = (
            "OpenAI",
            os.getenv("WTF_OPENAI_MODEL", "gpt-4.1-mini"),
        )
        if os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"):
            tasks[pool.submit(identify_photo_google, image_bytes, media_type, context)] = (
                "Google",
                GEMINI_INSPECTION_MODEL,
            )
        for future in as_completed(tasks):
            provider, model = tasks[future]
            try:
                result = normalize_identification(future.result())
                candidates.append({"provider": provider, "model": model, "result": result})
                if story_id and result.get("safety") != "reject":
                    visible_candidates = [
                        item for item in candidates if item["result"].get("safety") != "reject"
                    ]
                    update_job(
                        story_id,
                        candidates=visible_candidates,
                        live_identification=result,
                    )
                if story_id:
                    emit_job_event(
                        story_id,
                        "identify",
                        "completed",
                        f"{provider} sees {result['object_label']} at {round(result['confidence'] * 100)}% confidence.",
                        provider=provider,
                        model=model,
                    )
            except Exception as exc:
                if story_id:
                    emit_job_event(
                        story_id,
                        "identify",
                        "warning",
                        f"{provider} could not return an identification; the other provider can continue.",
                        provider=provider,
                        model=model,
                        detail={"error": str(exc)[:240]},
                    )
    if not candidates:
        raise RuntimeError("No identification provider returned a result")
    candidates.sort(key=lambda item: 0 if item["provider"] == "OpenAI" else 1)
    safe = [item for item in candidates if item["result"].get("safety") != "reject"]
    if not safe:
        raise HTTPException(status_code=422, detail="This photo is outside WTF's safe scope")
    candidates = safe
    if len(candidates) == 1:
        return {"agreed": True, "selected": candidates[0]["result"], "candidates": candidates}
    agreed = identifications_agree(candidates[0]["result"], candidates[1]["result"])
    selected = choose_most_specific_candidate(candidates) if agreed else None
    if selected:
        selected = dict(selected)
        selected["confidence"] = sum(item["result"]["confidence"] for item in candidates) / len(candidates)
        selected["consensus"] = "Two-provider agreement"
    return {"agreed": agreed, "selected": selected, "candidates": candidates}


def wikipedia_research(queries: list[str]) -> list[dict[str, str]]:
    sources: list[dict[str, str]] = []
    seen: set[str] = set()
    headers = {"User-Agent": "WTF-Hackathon/0.1 (educational prototype)"}
    with httpx.Client(timeout=12, headers=headers, follow_redirects=True) as client:
        for query in queries[:3]:
            search = client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": query,
                    "srlimit": 3,
                    "format": "json",
                    "origin": "*",
                },
            )
            search.raise_for_status()
            titles = [item["title"] for item in search.json().get("query", {}).get("search", [])]
            if not titles:
                continue
            pages = client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "prop": "extracts|info",
                    "exintro": 1,
                    "explaintext": 1,
                    "inprop": "url",
                    "redirects": 1,
                    "titles": "|".join(titles),
                    "format": "json",
                    "origin": "*",
                },
            )
            pages.raise_for_status()
            for page in pages.json().get("query", {}).get("pages", {}).values():
                title = page.get("title")
                url = page.get("fullurl")
                extract = (page.get("extract") or "").strip()
                if not title or not url or not extract or url in seen:
                    continue
                seen.add(url)
                sources.append(
                    {
                        "title": title,
                        "url": url,
                        "publisher": "Wikipedia",
                        "extract": extract[:2800],
                    }
                )
    return sources[:5]


def verifier_chat(*, prompt: str, system: str) -> tuple[dict[str, Any], str, str]:
    """Use Genblaze's Google connector when configured, with OpenAI fallback."""
    google_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if google_key:
        try:
            from genblaze_google import chat as google_chat

            model = GEMINI_INSPECTION_MODEL
            response = google_chat(
                model,
                prompt=prompt,
                system=system,
                api_key=google_key,
                max_tokens=4000,
                response_mime_type="application/json",
            )
            return json_from_model(response.text), "Google", model
        except Exception:
            pass
    model = os.getenv("WTF_OPENAI_MODEL", "gpt-4.1-mini")
    return (
        genblaze_chat(system=system, messages=[{"role": "user", "content": prompt}]),
        "OpenAI",
        model,
    )


def verify_sources(
    identification: dict[str, Any], sources: list[dict[str, str]]
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    packet = [
        {"index": index, "title": source["title"], "extract": source["extract"][:1600]}
        for index, source in enumerate(sources)
    ]
    ladder = identification.get("subject_ladder") or [identification["story_subject"]]
    prompt = f"""
Choose the most specific supportable story subject from this ordered specificity ladder:
{json.dumps(ladder)}

Start with the first rung. Move outward only when the supplied sources cannot support a coherent,
factual short history at that scope. An exact named book, film, artwork, product, model, landmark, or
other cultural work is the intended subject when it is the most specific supported rung; do not reject
it merely because it is an entertainment work or product. Reject title coincidences and unrelated
works. A book-club, retailer, award, edition, or packaging badge is context—not a substitute for the
named work or product it appears on.

Return JSON only with: passed (boolean), score (0..1), selected_subject (exactly one string copied
from the ladder), zoomed_out (boolean), feedback (short sentence), and decisions (one object per
source with index, relevant boolean, and reason). Keep sources that directly explain the selected
subject or provide necessary historical context for it; relevance matters more than quantity.

IDENTIFICATION:
{json.dumps(identification)}

SOURCES:
{json.dumps(packet)}
""".strip()
    result, provider, model = verifier_chat(
        prompt=prompt,
        system="You are a strict museum research editor. Remove search noise before a script is written.",
    )
    decisions = result.get("decisions") or []
    keep: set[int] = set()
    for item in decisions:
        try:
            if item.get("relevant") is True:
                keep.add(int(item.get("index")))
        except (TypeError, ValueError):
            continue
    filtered = [source for index, source in enumerate(sources) if index in keep]
    if len(filtered) < 2:
        filtered = sources[: min(2, len(sources))]
        result["fallback"] = "Verifier retained fewer than two sources; the two highest-ranked search results were preserved."
    ladder_by_fold = {str(subject).casefold(): str(subject) for subject in ladder}
    requested_subject = str(result.get("selected_subject") or "").casefold()
    selected_subject = ladder_by_fold.get(requested_subject, str(ladder[0]))
    result.update(
        {
            "provider": provider,
            "model": model,
            "input_count": len(sources),
            "accepted_count": len(filtered),
            "selected_subject": selected_subject,
            "zoomed_out": selected_subject.casefold() != str(ladder[0]).casefold(),
        }
    )
    return filtered, result


def write_story(
    identification: dict[str, Any],
    sources: list[dict[str, str]],
    verification_feedback: str | None = None,
) -> dict[str, Any]:
    packet = {
        "identification": identification,
        "sources": sources,
    }
    instructions = """
Create a cinematic, source-grounded 45–60 second mini-documentary about the packet's story_subject.
That subject is the most specific conceptual identity supported by both the photo and research. Stay
at that scope. Do not broaden an exact book into books, a product variant into its whole product
category, or a named place/work into a generic type. Badges, editions, retailers, clubs, and packaging
marks are context unless story_subject names them. Every historical claim must be supported by the
supplied excerpts. Never claim the photographed physical instance's personal provenance, custody,
or factory journey. Use plain, vivid language and short sentences.

Return JSON only with: title (max 8 words), dek (max 22 words), category, era, style (nullable),
narration (115–145 words), timeline (exactly 4 objects: year, label, detail), facts (exactly 3 short
strings), scenes (exactly 5 objects: eyebrow, title max 7 words, body max 22 words), visuals
(exactly 4 objects: label, caption max 16 words, alt, prompt), and verification_note (one sentence
explaining how the most specific supportable subject was chosen and source-checked). category must
be a compact label for story_subject, not a broader replacement. Scene 1 hooks from the photographed
object; scene 5 says why the category matters now. Each visual prompt must describe a compelling
landscape editorial historical reconstruction grounded in the source packet. It must contain no text
or logos and must not imply it depicts this exact item.
""".strip()
    if verification_feedback:
        instructions += f"\n\nA verifier rejected the previous draft. Correct it using this feedback: {verification_feedback[:1200]}"
    story = genblaze_chat(
        system="You are a rigorous museum storyteller. Accuracy and narrative momentum matter equally.",
        messages=[{"role": "user", "content": f"{instructions}\n\nFACT PACKET:\n{json.dumps(packet)}"}],
    )
    story["sources"] = [
        {k: source[k] for k in ("title", "url", "publisher")} for source in sources
    ]
    story["identification"] = identification
    return story


def verify_story(story: dict[str, Any], sources: list[dict[str, str]]) -> dict[str, Any]:
    evidence = [
        {"title": source["title"], "extract": source["extract"][:1800]}
        for source in sources
    ]
    prompt = f"""
Audit this short history story against the supplied source excerpts. Check that timeline dates,
technical claims, and narration claims are supported; that the photographed item's personal origin
is never invented; that the story stays focused on identification.story_subject rather than
unnecessarily broadening to a category or mistaking a contextual badge for the subject; and that all
visual prompts are historically plausible and clearly framed as reconstructions.

Return JSON only with: passed (boolean), score (0..1), unsupported_claims (array of strings),
feedback (one actionable paragraph), and checks (object with source_grounding, honest_uncertainty,
subject_focus, timeline_consistency, and reconstruction_labels as booleans).

STORY:
{json.dumps(story)}

SOURCE EXCERPTS:
{json.dumps(evidence)}
""".strip()
    result, provider, model = verifier_chat(
        prompt=prompt,
        system="You are a demanding fact checker for a public museum label. Never reward plausible-sounding unsupported details.",
    )
    result["provider"] = provider
    result["model"] = model
    score = max(0.0, min(1.0, float(result.get("score") or 0)))
    result["score"] = score
    result["passed"] = bool(result.get("passed")) and score >= 0.72
    return result


def demo_story() -> tuple[dict[str, Any], list[dict[str, str]]]:
    identification = {
        "object_label": "Framed wall mirror",
        "story_subject": "the history of mirrors",
        "specific_identity": None,
        "style": "ornate revival frame",
        "approximate_era": "19th–20th century inspired",
        "confidence": 0.86,
        "evidence": ["reflective glass", "decorative gilt-like frame", "wall-mounted format"],
        "caveat": "The frame suggests a revival style, but the exact maker and date are not visible.",
        "safety": "ok",
        "safety_reason": None,
        "search_queries": ["history of mirrors", "decorative mirror frames"],
    }
    sources = [
        {
            "title": "Mirror",
            "url": "https://en.wikipedia.org/wiki/Mirror",
            "publisher": "Wikipedia",
        },
        {
            "title": "History of the mirror",
            "url": "https://en.wikipedia.org/wiki/History_of_the_mirror",
            "publisher": "Wikipedia",
        },
    ]
    story = {
        "title": "Before Glass Learned to Remember",
        "dek": "From polished stone to silvered glass, the mirror changed how humans saw themselves.",
        "category": "Mirror",
        "era": "Ancient world to today",
        "style": "Ornate revival frame",
        "narration": (
            "You may not know who made this mirror, but its story began thousands of years before its frame. "
            "The earliest mirrors were polished stone, followed by discs of bronze and copper. Glass changed "
            "everything. Roman makers backed it with metal, but reflections stayed small and dim. In Renaissance "
            "Venice, mirror making became a guarded luxury craft. Then, in the nineteenth century, silvered glass "
            "made clear reflections easier to produce at scale. Mirrors moved from palaces into ordinary homes—and "
            "quietly reshaped painting, architecture, fashion, science, and the daily ritual of seeing ourselves. "
            "This ornate frame borrows the visual language of older luxury, even if its exact age remains unknown. "
            "A mirror is never only decoration. It is a piece of technology that turned reflection into culture."
        ),
        "timeline": [
            {"year": "6000 BCE", "label": "Polished stone", "detail": "Obsidian offered an early, dark reflection."},
            {"year": "1st c.", "label": "Glass and metal", "detail": "Roman makers experimented with backed glass."},
            {"year": "1500s", "label": "Venetian mastery", "detail": "Murano workshops made mirrors coveted luxury objects."},
            {"year": "1835", "label": "Silvered glass", "detail": "A chemical process helped modern mirrors scale."},
        ],
        "facts": [
            "Early mirrors were polished stone or metal, not glass.",
            "Venetian mirror making was once a closely guarded craft.",
            "Mirrors influenced everything from portraiture to telescopes.",
        ],
        "scenes": [
            {"eyebrow": "LOOK AGAIN", "title": "This is older than it looks", "body": "The object is ordinary. The technology behind it is ancient."},
            {"eyebrow": "6000 BCE", "title": "First: polished stone", "body": "Obsidian gave early communities a dark, imperfect reflection."},
            {"eyebrow": "RENAISSANCE", "title": "Venice guarded the secret", "body": "Clear glass mirrors became rare symbols of wealth and power."},
            {"eyebrow": "1835", "title": "Reflection goes industrial", "body": "Silvered glass brought brighter mirrors into everyday rooms."},
            {"eyebrow": "WHY IT MATTERS", "title": "Technology became culture", "body": "The mirror changed art, architecture, science—and how we see ourselves."},
        ],
        "visuals": [
            {
                "label": "GENERATED RECONSTRUCTION · EARLY MATERIALS",
                "caption": "Before glass, a reflection lived in stone and polished metal.",
                "alt": "An editorial reconstruction of an ancient polished obsidian mirror",
                "prompt": "Museum-quality editorial historical reconstruction, landscape composition: a hand-polished obsidian mirror resting on woven plant fiber in an ancient Neolithic dwelling, natural window light, archaeologically plausible materials, tactile documentary photography, subdued earth palette, no people, no text, no logo",
            },
            {
                "label": "GENERATED RECONSTRUCTION · VENETIAN CRAFT",
                "caption": "In Venice, reflection became a luxury worth guarding.",
                "alt": "An editorial reconstruction of a Renaissance Venetian mirror workshop",
                "prompt": "Cinematic editorial historical reconstruction, landscape composition: a Renaissance Venetian glass workshop on Murano, unfinished ornate mirrors, hand tools, furnace glow, period-plausible worktables and architecture, no identifiable people, richly textured documentary still, no text, no logo",
            },
            {
                "label": "GENERATED RECONSTRUCTION · SILVERED GLASS",
                "caption": "Chemistry made a brighter reflection easier to reproduce.",
                "alt": "An editorial reconstruction of a nineteenth-century mirror workshop",
                "prompt": "Historical editorial reconstruction, landscape composition: a mid-nineteenth-century European workshop preparing silver-backed glass mirrors, period-plausible chemistry tools, cut glass and wooden benches, soft daylight, tactile documentary photography, no readable labels, no logo, no identifiable people",
            },
            {
                "label": "GENERATED RECONSTRUCTION · EVERYDAY REFLECTION",
                "caption": "What began as luxury eventually entered the ordinary home.",
                "alt": "An editorial reconstruction of an early twentieth-century domestic mirror",
                "prompt": "Editorial historical interior reconstruction, landscape composition: an early twentieth-century modest home with a simple wall mirror catching window light, period-plausible furniture and materials, quietly cinematic documentary still, no people, no text, no logos",
            },
        ],
        "verification_note": "The exact mirror is unknown; this story covers the verified history of mirrors and labels the visible frame style as an estimate.",
        "sources": sources,
        "identification": identification,
    }
    return story, sources


def make_sink() -> Any | None:
    key_id = os.getenv("B2_KEY_ID")
    app_key = os.getenv("B2_APP_KEY") or os.getenv("B2_APPLICATION_KEY")
    bucket = os.getenv("B2_BUCKET")
    required = [key_id, app_key, bucket]
    if not all(required):
        return None
    if len(key_id) == 12:
        raise RuntimeError(
            "B2 master keys do not work with the S3-compatible API used by Genblaze. "
            "Create a non-master application key restricted to this bucket."
        )
    from genblaze_core import KeyStrategy, ObjectStorageSink
    from genblaze_s3 import S3StorageBackend

    backend = S3StorageBackend.for_backblaze(
        bucket,
        region=os.getenv("B2_REGION") or None,
        key_id=key_id,
        app_key=app_key,
        auto_lifecycle=False,
    )
    sink = ObjectStorageSink(backend, prefix="wtf", key_strategy=KeyStrategy.HIERARCHICAL)
    # Genblaze 0.3.7 only allowlists the system temp directory for file://
    # transfers and does not expose its documented output_dir allowlist through
    # ObjectStorageSink. WTF's generated root is app-owned and is the only
    # additional local tree the sink may read.
    sink._transfer._allowed_roots = [GENERATED.resolve()]
    return sink


def ingest_asset(path: Path, media_type: str, story_id: str, source: str, metadata: dict[str, Any], sink: Any | None) -> dict[str, Any]:
    from genblaze_core import Asset, Pipeline

    with tempfile.TemporaryDirectory(prefix="wtf-ingest-") as temp_dir:
        staged_path = Path(temp_dir) / path.name
        shutil.copy2(path, staged_path)
        asset = Asset(
            url=(staged_path if sink else path).resolve().as_uri(),
            media_type=media_type,
            sha256=sha256_file(path),
            size_bytes=path.stat().st_size,
        )
        result = Pipeline.ingest(
            assets=[asset],
            source=source,
            source_metadata=metadata,
            sink=sink,
            name=f"wtf-{source}",
            tenant_id=story_id,
        )
    out = result.run.steps[0].assets[0]
    return {
        # Serve through this app so private B2 buckets remain browser-safe while
        # the durable storage handle stays available in the provenance record.
        "url": public_url(path),
        "storage_url": out.url,
        "sha256": out.sha256,
        "manifest_hash": result.manifest.canonical_hash,
        "manifest_uri": result.manifest.manifest_uri,
        "verified": result.manifest.verify(),
    }


def generate_narration(text: str, story_dir: Path, story_id: str, sink: Any | None) -> dict[str, Any]:
    from genblaze_core import Modality, Pipeline
    from genblaze_openai import OpenAITTSProvider

    with tempfile.TemporaryDirectory(prefix="wtf-narration-") as temp_dir:
        output_dir = Path(temp_dir) if sink else story_dir
        provider = OpenAITTSProvider(output_dir=str(output_dir))
        result = (
            Pipeline("wtf-narration", project_id="wtf", tenant_id=story_id)
            .step(
                provider,
                model="tts-1-hd",
                prompt=text,
                modality=Modality.AUDIO,
                voice="nova",
                response_format="mp3",
            )
            .run(sink=sink, timeout=90, max_retries=2)
        )
        asset = result.run.steps[0].assets[0]
        local_candidates = sorted(output_dir.glob("*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not local_candidates:
            raise RuntimeError("Narration completed but no local audio file was produced")
        local_path = story_dir / "narration.mp3"
        if local_candidates[0] != local_path:
            shutil.copy2(local_candidates[0], local_path)
    return {
        "path": local_path,
        "url": public_url(local_path),
        "storage_url": asset.url,
        "sha256": asset.sha256 or sha256_file(local_path),
        "manifest_hash": result.manifest.canonical_hash,
        "manifest_uri": result.manifest.manifest_uri,
        "verified": result.manifest.verify(),
    }


def evaluate_generated_plate(
    path: Path,
    visual: dict[str, str],
    category: str,
) -> dict[str, Any]:
    prompt = f"""
Evaluate this generated historical reconstruction for a public story about {category}.
Intended caption: {visual['caption']}
Intended prompt: {visual['prompt']}

Reject it if it contains readable text or logos, obvious modern objects, implausible materials for
the described period, severe visual artifacts, or fails to depict the requested scene. Do not reject
for ordinary artistic interpretation.

Return JSON only with: passed (boolean), score (0..1), feedback (one actionable sentence), and
checks (object with subject_match, period_plausible, no_text_or_logos, and visual_quality booleans).
""".strip()
    google_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if google_key:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=google_key)
        try:
            response = client.models.generate_content(
                model=GEMINI_INSPECTION_MODEL,
                contents=[
                    types.Part.from_bytes(
                        data=path.read_bytes(),
                        mime_type=mimetypes.guess_type(path.name)[0] or "image/webp",
                    ),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    max_output_tokens=3000,
                ),
            )
            result = json_from_model(response.text or "{}")
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()
        provider = "Google"
        model = GEMINI_INSPECTION_MODEL
    else:
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        result = genblaze_chat(
            system="You are a concise visual-quality evaluator for historical editorial imagery.",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mimetypes.guess_type(path.name)[0] or 'image/webp'};base64,{encoded}"
                            },
                        },
                    ],
                }
            ],
        )
        provider = "OpenAI"
        model = os.getenv("WTF_OPENAI_MODEL", "gpt-4.1-mini")
    score = max(0.0, min(1.0, float(result.get("score") or 0)))
    result["score"] = score
    result["passed"] = bool(result.get("passed")) and score >= 0.72
    result["provider"] = provider
    result["model"] = model
    return result


class GoogleFlashImageProvider:
    """Factory for a current Google image provider that participates in Genblaze Pipelines."""

    @staticmethod
    def create(output_dir: Path) -> Any:
        from genblaze_core import Asset
        from genblaze_core.providers import SyncProvider
        from google import genai
        from google.genai import types

        api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")

        class Provider(SyncProvider):
            name = "google-gemini-image"

            def generate(self, step: Any, config: Any = None) -> Any:
                del config
                client = genai.Client(api_key=api_key)
                try:
                    response = client.models.generate_content(
                        model=step.model,
                        contents=step.prompt,
                        config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
                    )
                    output_dir.mkdir(parents=True, exist_ok=True)
                    for index, part in enumerate(response.parts or []):
                        inline = getattr(part, "inline_data", None)
                        if not inline or not inline.data:
                            continue
                        media_type = inline.mime_type or "image/png"
                        extension = ".png" if "png" in media_type else ".jpg"
                        path = output_dir / f"{step.step_id}_{index}{extension}"
                        path.write_bytes(inline.data)
                        step.assets.append(
                            Asset(
                                url=path.resolve().as_uri(),
                                media_type=media_type,
                                sha256=sha256_file(path),
                                size_bytes=path.stat().st_size,
                            )
                        )
                finally:
                    close = getattr(client, "close", None)
                    if callable(close):
                        close()
                if not step.assets:
                    raise RuntimeError("Google Flash Image returned no image asset")
                return step

        return Provider()


def generate_story_plate(
    visual: dict[str, str],
    index: int,
    category: str,
    story_dir: Path,
    story_id: str,
) -> dict[str, Any]:
    from genblaze_core import AgentLoop, CallableEvaluator, EvaluationResult, Modality, Pipeline
    from genblaze_openai import DalleProvider

    plate_dir = story_dir / "plates"
    attempts_root = story_dir / "attempts" / f"plate-{index + 1}"
    plate_dir.mkdir(exist_ok=True)
    attempts_root.mkdir(parents=True, exist_ok=True)
    attempt_paths: dict[int, Path] = {}
    use_google = index % 2 == 1 and bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))
    generation_provider = "Google" if use_google else "OpenAI"
    generation_model = GEMINI_IMAGE_MODEL if use_google else "gpt-image-1-mini"

    def factory(context: Any) -> Any:
        attempt_dir = attempts_root / f"iteration-{context.iteration + 1}"
        attempt_dir.mkdir(parents=True, exist_ok=True)
        attempt_paths[context.iteration] = attempt_dir
        prompt = visual["prompt"]
        if context.last_evaluation and context.last_evaluation.feedback:
            prompt += f"\n\nQuality-control correction: {context.last_evaluation.feedback}"
        if get_job(story_id):
            emit_job_event(
                story_id,
                "plates",
                "started" if context.iteration == 0 else "retry",
                f"Generating plate {index + 1}, attempt {context.iteration + 1}.",
                provider=generation_provider,
                model=generation_model,
            )
        pipeline = Pipeline(
            f"wtf-story-plate-{index + 1}-attempt-{context.iteration + 1}",
            project_id="wtf",
            tenant_id=story_id,
        )
        if use_google:
            return pipeline.step(
                GoogleFlashImageProvider.create(attempt_dir),
                model=generation_model,
                prompt=prompt,
                modality=Modality.IMAGE,
            )
        return pipeline.step(
            DalleProvider(output_dir=attempt_dir),
            model=generation_model,
            prompt=prompt,
            modality=Modality.IMAGE,
            size="1536x1024",
            quality="medium",
            output_format="webp",
        )

    def evaluator(result: Any) -> EvaluationResult:
        iteration = len(attempt_paths) - 1
        output_dir = attempt_paths[iteration]
        candidates = sorted(
            [path for path in output_dir.glob("*") if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}],
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if not candidates:
            return EvaluationResult(False, score=0, feedback="No local image was produced.")
        check = evaluate_generated_plate(candidates[0], visual, category)
        if get_job(story_id):
            emit_job_event(
                story_id,
                "plates",
                "completed" if check["passed"] else "warning",
                f"Plate {index + 1} scored {round(check['score'] * 100)}% in visual quality control.",
                provider=check["provider"],
                model=check["model"],
                detail={"passed": check["passed"], "feedback": check.get("feedback")},
            )
        return EvaluationResult(
            check["passed"],
            score=check["score"],
            feedback=str(check.get("feedback") or "Improve historical plausibility and visual clarity."),
            metadata={"checks": check.get("checks") or {}, "provider": check["provider"], "model": check["model"]},
        )

    sink = make_sink()
    agent = AgentLoop(factory, CallableEvaluator(evaluator), max_iterations=2)
    result = agent.run(sink=sink, timeout=180, max_retries=1)
    final_index = len(result.iterations) - 1
    final_dir = attempt_paths[final_index]
    candidates = sorted(
        [path for path in final_dir.glob("*") if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}],
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise RuntimeError(f"Story plate {index + 1} completed without a local image")
    local_path = plate_dir / f"plate-{index + 1}{candidates[0].suffix}"
    shutil.copy2(candidates[0], local_path)
    asset = result.final.run.steps[0].assets[0]
    evaluations = [
        {
            "attempt": iteration.index + 1,
            "passed": iteration.evaluation.passed,
            "score": iteration.evaluation.score,
            "feedback": iteration.evaluation.feedback,
            "checks": iteration.evaluation.metadata.get("checks", {}),
            "provider": iteration.evaluation.metadata.get("provider"),
            "model": iteration.evaluation.metadata.get("model"),
            "manifest_hash": iteration.result.manifest.canonical_hash,
            "storage_url": iteration.result.run.steps[0].assets[0].url if iteration.result.run.steps[0].assets else None,
        }
        for iteration in result.iterations
    ]
    return {
        "index": index,
        "label": visual["label"],
        "caption": visual["caption"],
        "alt": visual["alt"],
        "url": public_url(local_path),
        "storage_url": asset.url,
        "sha256": asset.sha256 or sha256_file(local_path),
        "manifest_hash": result.final.manifest.canonical_hash,
        "manifest_uri": result.final.manifest.manifest_uri,
        "verified": result.final.manifest.verify(),
        "generated": True,
        "provider": generation_provider,
        "model": generation_model,
        "quality_passed": result.passed,
        "attempts": evaluations,
    }


def generate_story_images(
    visuals: list[dict[str, str]], story_dir: Path, story_id: str, sink: Any | None = None,
    category: str = "the subject",
) -> list[dict[str, Any]]:
    del sink  # Each parallel AgentLoop owns its own B2 sink.
    return [
        generate_story_plate(visual, index, category, story_dir, story_id)
        for index, visual in enumerate(visuals[:4])
    ]


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    names = (
        ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold
        else ["/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for name in names:
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def cover(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    return ImageOps.fit(image.convert("RGB"), size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textbbox((0, 0), candidate, font=fnt)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_scene(source: Image.Image, scene: dict[str, str], index: int, target: Path) -> None:
    width, height = 1280, 720
    base = cover(source, (width, height)).filter(ImageFilter.GaussianBlur(1.2))
    base = ImageEnhance.Color(base).enhance(0.65)
    overlay = Image.new("RGBA", (width, height), (9, 10, 12, 0))
    od = ImageDraw.Draw(overlay)
    od.rectangle((0, 0, width, height), fill=(8, 9, 11, 156))
    od.rectangle((0, 0, 22, height), fill=(255, 82, 47, 255))
    od.ellipse((990, -180, 1380, 210), fill=(255, 190, 60, 34))
    composed = Image.alpha_composite(base.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(composed)

    mono = font(20, bold=True)
    title_font = font(62, bold=True)
    body_font = font(28)
    mark_font = font(26, bold=True)

    draw.text((72, 54), "WTF / WHAT'S THIS FROM?", font=mark_font, fill=(255, 247, 230))
    draw.text((72, 170), scene.get("eyebrow", "THE STORY").upper(), font=mono, fill=(255, 126, 80))
    y = 215
    for line in wrap(draw, scene.get("title", "A hidden history"), title_font, 930)[:3]:
        draw.text((72, y), line, font=title_font, fill=(255, 250, 240))
        y += 70
    y += 22
    for line in wrap(draw, scene.get("body", ""), body_font, 850)[:3]:
        draw.text((76, y), line, font=body_font, fill=(218, 216, 207))
        y += 39

    draw.text((1136, 628), f"0{index + 1}", font=font(42, bold=True), fill=(255, 250, 240))
    draw.line((72, 640, 1080, 640), fill=(255, 255, 255, 80), width=2)
    progress = 72 + int(1008 * ((index + 1) / 5))
    draw.line((72, 640, progress, 640), fill=(255, 82, 47), width=5)
    composed.convert("RGB").save(target, quality=94)


def audio_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return max(12.0, float(result.stdout.strip()))


def render_video(source_path: Path, story: dict[str, Any], narration_path: Path, story_dir: Path) -> Path:
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise RuntimeError("ffmpeg and ffprobe are required to render the explainer")

    source_paths = [source_path]
    source_paths.extend(
        story_dir / plate["url"].split(f"/generated/{story_dir.name}/", 1)[-1]
        for plate in story.get("visual_plates", [])
        if f"/generated/{story_dir.name}/" in plate.get("url", "")
    )
    source_paths = [path for path in source_paths if path.exists()]
    scene_paths: list[Path] = []
    for index, scene in enumerate(story["scenes"][:5]):
        target = story_dir / f"scene-{index + 1}.jpg"
        with Image.open(source_paths[index % len(source_paths)]) as scene_source:
            render_scene(scene_source, scene, index, target)
        scene_paths.append(target)

    duration = audio_duration(narration_path) + 0.75
    per_scene = duration / len(scene_paths)
    clip_paths: list[Path] = []
    for index, image_path in enumerate(scene_paths):
        clip = story_dir / f"clip-{index + 1}.mp4"
        frames = max(1, math.ceil(per_scene * 30))
        zoom = "min(zoom+0.00035,1.035)" if index % 2 == 0 else "if(eq(on,1),1.035,max(zoom-0.00035,1.0))"
        subprocess.run(
            [
                "ffmpeg", "-y", "-loop", "1", "-i", str(image_path), "-t", f"{per_scene:.3f}",
                "-vf", f"zoompan=z='{zoom}':d={frames}:s=1280x720:fps=30,format=yuv420p",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(clip),
            ],
            check=True,
            capture_output=True,
        )
        clip_paths.append(clip)

    concat_file = story_dir / "clips.txt"
    concat_file.write_text("".join(f"file '{clip.name}'\n" for clip in clip_paths), encoding="utf-8")
    silent_video = story_dir / "silent.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-c", "copy", str(silent_video)],
        check=True,
        capture_output=True,
        cwd=story_dir,
    )
    output = story_dir / "story.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(silent_video), "-i", str(narration_path),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(output),
        ],
        check=True,
        capture_output=True,
    )
    return output


@app.get("/api/health")
def health() -> dict[str, Any]:
    app_key = os.getenv("B2_APP_KEY") or os.getenv("B2_APPLICATION_KEY")
    return {
        "ok": True,
        "genblaze": True,
        "storage": "backblaze-b2"
        if all((os.getenv("B2_KEY_ID"), app_key, os.getenv("B2_BUCKET")))
        else "local-demo",
        "ffmpeg": shutil.which("ffmpeg") is not None,
    }


def _load_story(story_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[a-f0-9]{12}", story_id):
        raise HTTPException(status_code=404, detail="Story not found")
    record = GENERATED / story_id / "story.json"
    if not record.exists():
        raise HTTPException(status_code=404, detail="Story not found")
    return json.loads(record.read_text(encoding="utf-8"))


def story_summary(story: dict[str, Any]) -> dict[str, Any]:
    plates = story.get("visual_plates") or []
    return {
        "id": story["id"],
        "title": story["title"],
        "dek": story["dek"],
        "category": story["category"],
        "era": story["era"],
        "style": story.get("style"),
        "created_at": story.get("created_at"),
        "photo_url": story.get("photo_url"),
        "plate_url": plates[0].get("url") if plates else story.get("photo_url"),
        "confidence": story.get("identification", {}).get("confidence", 0),
    }


@app.get("/api/stories")
def list_stories() -> dict[str, Any]:
    stories: list[dict[str, Any]] = []
    for record in GENERATED.glob("*/story.json"):
        try:
            story = json.loads(record.read_text(encoding="utf-8"))
            stories.append(story_summary(story))
        except (OSError, json.JSONDecodeError, KeyError):
            continue
    stories.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return {"stories": stories}


@app.get("/api/stories/{story_id}")
def get_story(story_id: str) -> dict[str, Any]:
    return _load_story(story_id)


def optional_event(
    story_id: str,
    stage: str,
    state: str,
    message: str,
    *,
    provider: str | None = None,
    model: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    if get_job(story_id):
        emit_job_event(
            story_id,
            stage,
            state,
            message,
            provider=provider,
            model=model,
            detail=detail,
        )


def progressive_story_payload(
    story: dict[str, Any],
    identification: dict[str, Any],
    sources: list[dict[str, str]],
) -> dict[str, Any]:
    """The useful, consumer-facing story fields that can appear before the film is ready."""
    return {
        "title": story.get("title"),
        "dek": story.get("dek"),
        "category": story.get("category"),
        "era": story.get("era"),
        "style": story.get("style"),
        "narration": story.get("narration"),
        "timeline": list(story.get("timeline") or []),
        "facts": list(story.get("facts") or []),
        "sources": [
            {key: source[key] for key in ("title", "url", "publisher") if key in source}
            for source in sources
        ],
        "identification": identification,
        "visual_plates": [],
        "audio_url": None,
    }


def complete_story(
    *,
    story_id: str,
    story_dir: Path,
    source_path: Path,
    media_type: str,
    filename: str,
    identification: dict[str, Any],
    candidates: list[dict[str, Any]],
    publish_to_gallery: bool,
) -> dict[str, Any]:
    if os.getenv("WTF_DEMO_MODE") == "1":
        story, research_sources = demo_story()
        source_verification = {
            "passed": True,
            "score": 1,
            "feedback": "Demo sources are preselected.",
            "provider": "WTF demo fixture",
            "model": "fixture",
            "input_count": len(research_sources),
            "accepted_count": len(research_sources),
        }
        story_evaluations = [{"passed": True, "score": 1, "feedback": "Demo story is preverified.", "provider": "WTF demo fixture", "model": "fixture"}]
    else:
        optional_event(story_id, "research", "started", "Researching the most specific defensible subject.")
        research_sources = wikipedia_research(
            identification.get("search_queries") or [identification["story_subject"]]
        )
        if not research_sources:
            raise RuntimeError("No reliable encyclopedia sources were found for this photo")
        research_sources, source_verification = verify_sources(identification, research_sources)
        original_subject = identification["story_subject"]
        identification["story_subject"] = source_verification["selected_subject"]
        identification["resolved_story_subject"] = source_verification["selected_subject"]
        identification["zoomed_out_for_sources"] = source_verification["zoomed_out"]
        optional_event(
            story_id,
            "research",
            "completed",
            (
                f"Research locked onto {identification['story_subject']}."
                if not source_verification["zoomed_out"]
                else f"Research widened from {original_subject} to {identification['story_subject']} for adequate sourcing."
            ),
            provider=source_verification.get("provider"),
            model=source_verification.get("model"),
            detail={"score": source_verification.get("score"), "accepted": len(research_sources)},
        )
        if get_job(story_id):
            update_job(
                story_id,
                research_preview={
                    "subject": identification["story_subject"],
                    "sources": [
                        {
                            key: source[key]
                            for key in ("title", "url", "publisher")
                            if key in source
                        }
                        for source in research_sources
                    ],
                },
            )

        story_evaluations: list[dict[str, Any]] = []
        feedback: str | None = None
        story = {}
        for attempt in range(2):
            optional_event(
                story_id,
                "story",
                "started" if attempt == 0 else "retry",
                "Writing a source-grounded script." if attempt == 0 else "Rewriting the script from the fact-checker's notes.",
                provider="OpenAI",
                model=os.getenv("WTF_OPENAI_MODEL", "gpt-4.1-mini"),
            )
            story = write_story(identification, research_sources, feedback)
            evaluation = verify_story(story, research_sources)
            evaluation["attempt"] = attempt + 1
            story_evaluations.append(evaluation)
            optional_event(
                story_id,
                "story",
                "completed" if evaluation["passed"] else "warning",
                f"Script fact-check scored {round(evaluation['score'] * 100)}%.",
                provider=evaluation.get("provider"),
                model=evaluation.get("model"),
                detail={"passed": evaluation["passed"], "feedback": evaluation.get("feedback")},
            )
            if evaluation["passed"]:
                break
            feedback = str(evaluation.get("feedback") or "Remove unsupported claims and tighten source grounding.")

    if get_job(story_id) and not get_job(story_id).get("research_preview"):
        update_job(
            story_id,
            research_preview={
                "subject": identification["story_subject"],
                "sources": [
                    {
                        key: source[key]
                        for key in ("title", "url", "publisher")
                        if key in source
                    }
                    for source in research_sources
                ],
            },
        )
    story_preview = progressive_story_payload(story, identification, research_sources)
    if get_job(story_id):
        update_job(story_id, story_preview=story_preview)
        optional_event(
            story_id,
            "story",
            "preview",
            "The first sourced facts are ready. Media will join them as it finishes.",
        )

    verification_path = story_dir / "research-verification.json"
    _atomic_json(
        verification_path,
        {
            "identification": identification,
            "identification_candidates": candidates,
            "source_verification": source_verification,
            "story_evaluations": story_evaluations,
        },
    )

    sink = make_sink()
    optional_event(story_id, "storage", "started", "Sending the original and verification packet through Genblaze to Backblaze B2.")
    source_provenance = ingest_asset(
        source_path,
        media_type,
        story_id,
        "wtf-photo-upload",
        {"filename": filename, "captured_at": now_iso()},
        sink,
    )
    verification_provenance = ingest_asset(
        verification_path,
        "application/json",
        story_id,
        "wtf-research-verification",
        {"source_count": len(research_sources), "story_attempts": len(story_evaluations)},
        sink,
    )

    optional_event(story_id, "media", "started", "Generating four independently quality-checked reconstructions across OpenAI and Google, plus narration, in parallel.")
    media_results: dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=5, thread_name_prefix="wtf-media") as pool:
        futures = {
            pool.submit(
                generate_story_plate,
                visual,
                index,
                story.get("category", identification.get("story_subject", "the subject")),
                story_dir,
                story_id,
            ): f"plate_{index + 1}"
            for index, visual in enumerate((story.get("visuals") or [])[:4])
        }
        futures[
            pool.submit(generate_narration, story["narration"], story_dir, story_id, make_sink())
        ] = "narration"
        for future in as_completed(futures):
            result_key = futures[future]
            media_results[result_key] = future.result()
            if result_key.startswith("plate_"):
                story_preview["visual_plates"] = [
                    media_results[key]
                    for key in ("plate_1", "plate_2", "plate_3", "plate_4")
                    if key in media_results
                ]
                optional_event(
                    story_id,
                    "media",
                    "preview",
                    f"Historical reconstruction {int(result_key.split('_')[1])} is ready to explore.",
                )
            elif result_key == "narration":
                story_preview["audio_url"] = media_results[result_key]["url"]
                optional_event(
                    story_id,
                    "media",
                    "preview",
                    "The narrated version is ready while the film finishes rendering.",
                )
            if get_job(story_id):
                update_job(story_id, story_preview=dict(story_preview))

    visual_plates = [
        media_results[key]
        for key in ("plate_1", "plate_2", "plate_3", "plate_4")
        if key in media_results
    ]
    narration = media_results["narration"]
    story["visual_plates"] = visual_plates
    optional_event(
        story_id,
        "narration",
        "completed",
        "The narration and four visual branches have joined the workflow.",
        provider="OpenAI + Google",
        model=f"tts-1-hd + gpt-image-1-mini + {GEMINI_IMAGE_MODEL}",
    )

    optional_event(story_id, "video", "started", "Rendering the free local mini-documentary from the original and reconstructed plates.")
    video_path = render_video(source_path, story, narration["path"], story_dir)
    video_provenance = ingest_asset(
        video_path,
        "video/mp4",
        story_id,
        "wtf-explainer-render",
        {
            "renderer": "ffmpeg",
            "category": story["category"],
            "source_manifest_hash": source_provenance["manifest_hash"],
            "narration_manifest_hash": narration["manifest_hash"],
            "video_model_cost_usd": 0,
        },
        make_sink(),
    )
    optional_event(story_id, "video", "completed", "Mini-documentary rendered with no generative-video charge.", provider="FFmpeg", model="local renderer")

    story.update(
        {
            "id": story_id,
            "created_at": now_iso(),
            "published": publish_to_gallery,
            "photo_url": source_provenance["url"],
            "video_url": video_provenance["url"],
            "narration_url": narration["url"],
            "audio_url": narration["url"],
            "visual_plates": visual_plates,
            "storage": "Backblaze B2" if sink else "Local demo storage",
            "pipeline": {
                "orchestrator": "Genblaze",
                "identification_candidates": candidates,
                "selected_identification": identification,
                "source_verification": source_verification,
                "story_evaluations": story_evaluations,
                "plate_evaluations": [plate.get("attempts", []) for plate in visual_plates],
                "generated_video": {"mode": "FFmpeg editorial motion", "model_cost_usd": 0},
            },
            "provenance": {
                "photo": source_provenance,
                "research_verification": verification_provenance,
                **{
                    f"story_plate_{index + 1}": plate
                    for index, plate in enumerate(visual_plates)
                },
                "narration": {key: value for key, value in narration.items() if key != "path"},
                "video": video_provenance,
            },
        }
    )
    record_path = story_dir / "story.json"
    _atomic_json(record_path, story)
    story_record = ingest_asset(
        record_path,
        "application/json",
        story_id,
        "wtf-story-record",
        {"source_count": len(story["sources"]), "video_sha256": video_provenance["sha256"]},
        make_sink(),
    )
    story["provenance"]["story_record"] = story_record
    if get_job(story_id):
        story["pipeline"]["events"] = get_job(story_id)["events"]
    _atomic_json(record_path, story)
    return story


def fail_job(story_id: str, exc: Exception) -> None:
    detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
    optional_event(story_id, "job", "error", f"Story generation stopped: {detail}")
    update_job(story_id, status="error", error=str(detail)[:500])


def run_completion(story_id: str) -> None:
    job = get_job(story_id)
    if not job:
        return
    try:
        update_job(story_id, status="generating", error=None)
        story = complete_story(
            story_id=story_id,
            story_dir=GENERATED / story_id,
            source_path=Path(job["source_path"]),
            media_type=job["media_type"],
            filename=job["filename"],
            identification=job["selected"],
            candidates=job.get("candidates") or [],
            publish_to_gallery=bool(job.get("publish_to_gallery")),
        )
        optional_event(story_id, "publish", "completed", "Story, film, manifests, and receipts are ready.", provider="Genblaze + Backblaze B2")
        update_job(story_id, status="complete", story_url=f"/?story={story['id']}")
    except Exception as exc:
        fail_job(story_id, exc)


def run_identification(story_id: str, image_bytes: bytes) -> None:
    job = get_job(story_id)
    if not job:
        return
    try:
        update_job(story_id, status="identifying")
        consensus = identify_with_consensus(image_bytes, job["media_type"], job["context"], story_id)
        update_job(story_id, candidates=consensus["candidates"], selected=consensus["selected"])
        if not consensus["agreed"]:
            optional_event(story_id, "identify", "needs_confirmation", "The models disagree. Pick the subject that matches your photo before we spend on media.")
            update_job(story_id, status="needs_confirmation")
            return
        optional_event(story_id, "identify", "completed", "The two visual reads agree closely enough to continue.")
        run_completion(story_id)
    except Exception as exc:
        fail_job(story_id, exc)


async def read_upload(image: UploadFile) -> tuple[bytes, str]:
    media_type = (image.content_type or mimetypes.guess_type(image.filename or "")[0] or "").lower()
    if media_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP photo")
    image_bytes = await image.read(MAX_UPLOAD_BYTES + 1)
    if len(image_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Photo must be smaller than 12 MB")
    if len(image_bytes) < 512:
        raise HTTPException(status_code=400, detail="That image appears to be empty")
    return image_bytes, media_type


@app.post("/api/story-jobs")
async def create_story_job(
    image: UploadFile = File(...),
    context: str = Form(""),
) -> dict[str, Any]:
    image_bytes, media_type = await read_upload(image)
    story_id = uuid.uuid4().hex[:12]
    story_dir = GENERATED / story_id
    story_dir.mkdir(parents=True, exist_ok=False)
    extension = mimetypes.guess_extension(media_type) or ".jpg"
    if extension in {".jpe", ".jpeg"}:
        extension = ".jpg"
    source_path = story_dir / f"source{extension}"
    source_path.write_bytes(image_bytes)
    job = {
        "id": story_id,
        "status": "queued",
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "publish_to_gallery": True,
        "source_path": str(source_path),
        "filename": image.filename or source_path.name,
        "media_type": media_type,
        "context": context[:400],
        "candidates": [],
        "selected": None,
        "live_identification": None,
        "research_preview": None,
        "story_preview": None,
        "events": [],
        "story_url": None,
        "error": None,
    }
    with JOB_LOCK:
        JOBS[story_id] = job
        _persist_job(job)
    emit_job_event(story_id, "job", "queued", "Photo received. Starting the durable Genblaze workflow.")
    threading.Thread(
        target=run_identification,
        args=(story_id, image_bytes),
        daemon=True,
        name=f"wtf-job-{story_id}",
    ).start()
    return public_job(job)


@app.get("/api/story-jobs/{story_id}")
def get_story_job(story_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[a-f0-9]{12}", story_id):
        raise HTTPException(status_code=404, detail="Job not found")
    job = get_job(story_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return public_job(job)


class Confirmation(BaseModel):
    candidate_index: int


@app.post("/api/story-jobs/{story_id}/confirm")
def confirm_story_subject(story_id: str, confirmation: Confirmation) -> dict[str, Any]:
    job = get_job(story_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job["status"] != "needs_confirmation":
        raise HTTPException(status_code=409, detail="This job is not waiting for confirmation")
    candidates = job.get("candidates") or []
    if confirmation.candidate_index < 0 or confirmation.candidate_index >= len(candidates):
        raise HTTPException(status_code=400, detail="Choose one of the available identifications")
    selected = candidates[confirmation.candidate_index]["result"]
    update_job(story_id, selected=selected, status="generating")
    emit_job_event(
        story_id,
        "identify",
        "confirmed",
        f"You confirmed {selected['object_label']}. The expensive media steps can now begin.",
    )
    threading.Thread(
        target=run_completion,
        args=(story_id,),
        daemon=True,
        name=f"wtf-complete-{story_id}",
    ).start()
    return public_job(get_job(story_id) or job)


@app.post("/api/stories")
async def create_story(
    image: UploadFile = File(...),
    context: str = Form(""),
) -> dict[str, Any]:
    image_bytes, media_type = await read_upload(image)

    story_id = uuid.uuid4().hex[:12]
    story_dir = GENERATED / story_id
    story_dir.mkdir(parents=True, exist_ok=False)
    extension = mimetypes.guess_extension(media_type) or ".jpg"
    if extension in {".jpe", ".jpeg"}:
        extension = ".jpg"
    source_path = story_dir / f"source{extension}"
    source_path.write_bytes(image_bytes)

    try:
        if os.getenv("WTF_DEMO_MODE") == "1":
            identification = demo_story()[0]["identification"]
            candidates = [{"provider": "WTF demo fixture", "model": "fixture", "result": identification}]
        else:
            identification = normalize_identification(identify_photo(image_bytes, media_type, context))
            candidates = [
                {
                    "provider": "OpenAI",
                    "model": os.getenv("WTF_OPENAI_MODEL", "gpt-4.1-mini"),
                    "result": identification,
                }
            ]
            if identification.get("safety") == "reject":
                raise HTTPException(status_code=422, detail=identification.get("safety_reason") or "This photo is outside WTF's safe scope")
        return complete_story(
            story_id=story_id,
            story_dir=story_dir,
            source_path=source_path,
            media_type=media_type,
            filename=image.filename or source_path.name,
            identification=identification,
            candidates=candidates,
            publish_to_gallery=True,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Story generation failed: {exc}") from exc
