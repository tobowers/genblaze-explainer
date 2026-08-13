import { assetUrl, authorizeB2, chatJson, downloadB2, generatePlate, generateSpeech, listB2Files, toProvenance, uploadB2, wikipediaResearch } from "../_lib/wtf";

export const runtime = "edge";

const MAX_UPLOAD = 12 * 1024 * 1024;
const ALLOWED_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);

export async function GET() {
  try {
    const auth = await authorizeB2();
    const files = await listB2Files(auth, "wtf/", 250);
    const storyFiles = files
      .filter((file) => file.fileName.endsWith("/story.json"))
      .sort((a, b) => (b.uploadTimestamp || 0) - (a.uploadTimestamp || 0))
      .slice(0, 60);
    const stories = (await Promise.all(storyFiles.map(async (file) => {
      const response = await downloadB2(auth, file.fileName);
      if (!response.ok) return null;
      const story = await response.json() as Record<string, unknown>;
      const plates = story.visual_plates as Array<{ url?: string }> | undefined;
      const identification = story.identification as { confidence?: number } | undefined;
      return {
        id: story.id,
        title: story.title,
        dek: story.dek,
        category: story.category,
        era: story.era,
        style: story.style,
        created_at: story.created_at || (file.uploadTimestamp ? new Date(file.uploadTimestamp).toISOString() : undefined),
        photo_url: story.photo_url,
        plate_url: plates?.[0]?.url || story.photo_url,
        confidence: identification?.confidence || 0,
      };
    }))).filter(Boolean);
    return Response.json({ stories }, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    console.error("story directory failed", error);
    return Response.json({ detail: error instanceof Error ? error.message : "The directory could not be loaded." }, { status: 500 });
  }
}

export async function POST(request: Request) {
  try {
    const form = await request.formData();
    const image = form.get("image");
    const context = String(form.get("context") || "").slice(0, 400);
    if (!(image instanceof File)) return Response.json({ detail: "Choose a photo to continue." }, { status: 400 });
    if (!ALLOWED_TYPES.has(image.type) || image.size > MAX_UPLOAD) return Response.json({ detail: "Use a JPG, PNG, or WebP photo under 12 MB." }, { status: 400 });

    const storyId = crypto.randomUUID().replaceAll("-", "").slice(0, 12);
    const imageBytes = new Uint8Array(await image.arrayBuffer());
    const imageData = `data:${image.type};base64,${bytesToBase64(imageBytes)}`;
    const identification = await chatJson([
      { role: "user", content: [
        { type: "text", text: `Analyze this photo for a history explainer. Choose the most specific conceptual identity supported by visible evidence, while distinguishing it from the unknowable provenance of this one physical instance. A readable book becomes that exact title and author—not books or a visible book-club badge. A branded package can retain its product, size, material, and variant before falling back to product, type, and category. Apply the same rule to works, landmarks, models, places, and designed objects. Build a ladder and zoom out only when evidence or research cannot support the narrower rung. Never invent unreadable text, ownership, factory journey, or serial history. Reject faces, license plates, private documents, and sensitive material. Return JSON only with object_label, story_subject, specific_identity (nullable), style (nullable), approximate_era (nullable), specificity_level (variant, named_subject, type, or category), subject_ladder (2–5 strings from most specific to broadest), scope_reason, confidence (0..1), evidence (short string array), caveat (one honest sentence), safety (ok or reject), safety_reason (nullable), and search_queries (three encyclopedia searches ordered from exact subject toward context). story_subject must equal the first ladder entry. User context: ${context || "none"}` },
        { type: "image_url", image_url: { url: imageData } },
      ] },
    ], "You are a careful visual historian. Preserve the most specific defensible conceptual identity; distinguish it from physical-instance provenance.") as Record<string, unknown>;

    if (identification.safety !== "ok") return Response.json({ detail: identification.safety_reason || "That photo is too sensitive to analyze." }, { status: 400 });
    const sources = await wikipediaResearch((identification.search_queries as string[]) || [String(identification.story_subject)]);
    if (!sources.length) throw new Error("No reliable reference sources were found for this object.");

    const story = await chatJson([
      { role: "user", content: `Create a cinematic, source-grounded 45–60 second narrated visual story about the most specific rung in identification.subject_ladder that the supplied sources can support. Start at the first rung and widen only if necessary. Preserve exact books, works, products, variants, models, and places; do not replace them with a broad category or a contextual badge, club, retailer, or edition. Never claim the photographed physical instance's custody or manufacturing journey. Every historical claim must be supported by the supplied excerpts. Return JSON only with title (max 8 words), dek (max 22 words), category (a compact label for the selected subject, not a broader replacement), era, style (nullable), resolved_subject, narration (115–145 words), timeline (exactly 4 objects with year, label, detail), facts (exactly 3 short strings), visuals (exactly 2 objects with label, caption max 16 words, alt, prompt), and verification_note (one sentence explaining the selected conceptual scope and source checking). Each visual prompt describes a landscape historical reconstruction without text or logos.\n\nFACT PACKET:\n${JSON.stringify({ identification, sources })}` },
    ], "You are a rigorous museum storyteller. Accuracy and narrative momentum matter equally.") as Record<string, unknown>;

    const auth = await authorizeB2();
    const extension = image.type === "image/png" ? "png" : image.type === "image/webp" ? "webp" : "jpg";
    const photoAsset = await uploadB2(auth, `source.${extension}`, imageBytes, image.type, storyId);
    const visuals = (story.visuals as Array<{ label: string; caption: string; alt: string; prompt: string }>).slice(0, 2);

    const [plateResults, speechResult] = await Promise.all([
      Promise.all(visuals.map(async (visual, index) => {
        try {
          const bytes = await generatePlate(visual.prompt);
          return await uploadB2(auth, `plate-${index + 1}.jpg`, bytes, "image/jpeg", storyId);
        } catch {
          return null;
        }
      })),
      generateSpeech(String(story.narration)).then((bytes) => uploadB2(auth, "narration.mp3", bytes, "audio/mpeg", storyId)).catch(() => null),
    ]);

    const visualPlates = visuals.map((visual, index) => {
      const asset = plateResults[index];
      return {
        ...(asset ? toProvenance(asset, request) : toProvenance(photoAsset, request)),
        label: asset ? visual.label : "SOURCE PHOTO · REFERENCE VIEW",
        caption: visual.caption,
        alt: asset ? visual.alt : `Uploaded ${String(identification.object_label)}`,
        generated: Boolean(asset),
      };
    });
    const publicStory = {
      id: storyId,
      created_at: new Date().toISOString(),
      title: story.title,
      dek: story.dek,
      category: story.category,
      era: story.era,
      style: story.style,
      narration: story.narration,
      timeline: story.timeline,
      facts: story.facts,
      sources: sources.map(({ title, url, publisher }) => ({ title, url, publisher })),
      verification_note: story.verification_note,
      photo_url: assetUrl(request, photoAsset.key),
      video_url: null,
      audio_url: speechResult ? assetUrl(request, speechResult.key) : null,
      visual_plates: visualPlates,
      storage: "Backblaze B2 · wtf-hackathon",
      published: true,
      identification,
      provenance: {
        photo: toProvenance(photoAsset, request),
        ...Object.fromEntries(plateResults.flatMap((asset, index) => asset ? [[`story_plate_${index + 1}`, toProvenance(asset, request)]] : [])),
        ...(speechResult ? { narration: toProvenance(speechResult, request) } : {}),
      },
    };
    const storyBytes = new TextEncoder().encode(JSON.stringify(publicStory));
    await uploadB2(auth, "story.json", storyBytes, "application/json", storyId);
    return Response.json(publicStory, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    console.error("story generation failed", error);
    return Response.json({ detail: error instanceof Error ? error.message : "The story could not be generated." }, { status: 500 });
  }
}

function bytesToBase64(bytes: Uint8Array) {
  let binary = "";
  const chunk = 0x8000;
  for (let index = 0; index < bytes.length; index += chunk) binary += String.fromCharCode(...bytes.subarray(index, index + chunk));
  return btoa(binary);
}
