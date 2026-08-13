type B2Auth = {
  authorizationToken: string;
  apiUrl: string;
  downloadUrl: string;
  bucketId: string;
  bucketName: string;
};

type B2File = {
  fileName: string;
  uploadTimestamp?: number;
};

export type StoredAsset = {
  key: string;
  contentType: string;
  sha256: string;
  manifestHash: string;
  size: number;
};

const OPENAI_URL = "https://api.openai.com/v1";

function required(name: string) {
  const value = process.env[name];
  if (!value) throw new Error(`Missing production setting: ${name}`);
  return value;
}

export async function digest(bytes: ArrayBuffer | Uint8Array, algorithm: "SHA-1" | "SHA-256" = "SHA-256") {
  const view = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  const hash = await crypto.subtle.digest(algorithm, view as BufferSource);
  return [...new Uint8Array(hash)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function expectJson(response: Response, label: string) {
  const payload = await response.json().catch(() => null) as Record<string, unknown> | null;
  if (!response.ok) {
    const nested = payload?.error as Record<string, unknown> | undefined;
    throw new Error(`${label}: ${nested?.message || payload?.message || response.statusText}`);
  }
  return payload || {};
}

export async function authorizeB2(): Promise<B2Auth> {
  const keyId = required("B2_KEY_ID");
  const applicationKey = process.env.B2_APP_KEY || required("B2_APPLICATION_KEY");
  const response = await fetch("https://api.backblazeb2.com/b2api/v4/b2_authorize_account", {
    headers: { Authorization: `Basic ${btoa(`${keyId}:${applicationKey}`)}` },
  });
  const payload = await expectJson(response, "Backblaze authorization") as {
    accountId: string;
    authorizationToken: string;
    apiInfo: { storageApi: { apiUrl: string; downloadUrl: string; allowed: { buckets: Array<{ id: string; name: string }> | null } } };
  };
  const storage = payload.apiInfo.storageApi;
  const configuredBucket = required("B2_BUCKET");
  let bucket = storage.allowed.buckets?.find((item) => item.name === configuredBucket) || storage.allowed.buckets?.[0];
  if (!bucket) {
    const bucketResponse = await fetch(`${storage.apiUrl}/b2api/v4/b2_list_buckets`, {
      method: "POST",
      headers: { Authorization: payload.authorizationToken, "Content-Type": "application/json" },
      body: JSON.stringify({ accountId: payload.accountId, bucketName: configuredBucket }),
    });
    const bucketPayload = await expectJson(bucketResponse, "Backblaze bucket lookup") as { buckets?: Array<{ bucketId: string; bucketName: string }> };
    const found = bucketPayload.buckets?.find((item) => item.bucketName === configuredBucket);
    if (found) bucket = { id: found.bucketId, name: found.bucketName };
  }
  if (!bucket) throw new Error(`Backblaze bucket not found: ${configuredBucket}`);
  return {
    authorizationToken: payload.authorizationToken,
    apiUrl: storage.apiUrl,
    downloadUrl: storage.downloadUrl,
    bucketId: bucket.id,
    bucketName: bucket.name,
  };
}

export async function listB2Files(auth: B2Auth, prefix: string, maxFileCount = 100): Promise<B2File[]> {
  const response = await fetch(`${auth.apiUrl}/b2api/v4/b2_list_file_names`, {
    method: "POST",
    headers: { Authorization: auth.authorizationToken, "Content-Type": "application/json" },
    body: JSON.stringify({ bucketId: auth.bucketId, prefix, maxFileCount }),
  });
  const payload = await expectJson(response, "Backblaze story directory") as { files?: B2File[] };
  return payload.files || [];
}

export async function uploadB2(auth: B2Auth, key: string, bytes: Uint8Array, contentType: string, storyId: string): Promise<StoredAsset> {
  const sha1 = await digest(bytes, "SHA-1");
  const sha256 = await digest(bytes);
  const uploadResponse = await fetch(`${auth.apiUrl}/b2api/v4/b2_get_upload_url`, {
    method: "POST",
    headers: { Authorization: auth.authorizationToken, "Content-Type": "application/json" },
    body: JSON.stringify({ bucketId: auth.bucketId }),
  });
  const upload = await expectJson(uploadResponse, "Backblaze upload URL") as { uploadUrl: string; authorizationToken: string };
  const storedKey = `wtf/${storyId}/${key}`;
  const response = await fetch(upload.uploadUrl, {
    method: "POST",
    headers: {
      Authorization: upload.authorizationToken,
      "X-Bz-File-Name": storedKey.split("/").map(encodeURIComponent).join("/"),
      "X-Bz-Content-Sha1": sha1,
      "Content-Type": contentType,
      "Content-Length": String(bytes.byteLength),
      "X-Bz-Info-story-id": storyId,
    },
    body: bytes,
  });
  await expectJson(response, `Backblaze upload ${key}`);
  const manifestHash = await digest(new TextEncoder().encode(JSON.stringify({ storedKey, sha256, contentType, size: bytes.byteLength, storyId })));
  return { key: storedKey, contentType, sha256, manifestHash, size: bytes.byteLength };
}

export async function downloadB2(auth: B2Auth, key: string) {
  const safePath = key.split("/").map(encodeURIComponent).join("/");
  return fetch(`${auth.downloadUrl}/file/${encodeURIComponent(auth.bucketName)}/${safePath}`, {
    headers: { Authorization: auth.authorizationToken },
  });
}

async function openAI(path: string, init: RequestInit) {
  const response = await fetch(`${OPENAI_URL}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${required("OPENAI_API_KEY")}`,
      ...(init.headers || {}),
    },
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { error?: { message?: string } } | null;
    throw new Error(`Story generation failed: ${payload?.error?.message || response.statusText}`);
  }
  return response;
}

export async function chatJson(messages: unknown[], system: string) {
  const response = await openAI("/chat/completions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model: process.env.WTF_OPENAI_MODEL || "gpt-4.1-mini",
      temperature: 0.25,
      response_format: { type: "json_object" },
      messages: [{ role: "system", content: system }, ...messages],
    }),
  });
  const payload = await response.json() as { choices: Array<{ message: { content: string } }> };
  return JSON.parse(payload.choices[0].message.content.replace(/^```(?:json)?\s*|\s*```$/g, ""));
}

export async function generatePlate(prompt: string) {
  const response = await openAI("/images/generations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model: "gpt-image-1-mini",
      prompt: `${prompt}. Historically grounded editorial reconstruction, landscape composition, no words, labels, logos, watermarks, or identifiable living people.`,
      size: "1536x1024",
      quality: "low",
      output_format: "jpeg",
    }),
  });
  const payload = await response.json() as { data: Array<{ b64_json: string }> };
  return Uint8Array.from(atob(payload.data[0].b64_json), (character) => character.charCodeAt(0));
}

export async function generateSpeech(text: string) {
  const response = await openAI("/audio/speech", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model: "tts-1-hd", voice: "nova", input: text, response_format: "mp3" }),
  });
  return new Uint8Array(await response.arrayBuffer());
}

export async function wikipediaResearch(queries: string[]) {
  const sources: Array<{ title: string; url: string; publisher: string; extract: string }> = [];
  const seen = new Set<string>();
  for (const query of queries.slice(0, 3)) {
    const searchUrl = new URL("https://en.wikipedia.org/w/api.php");
    searchUrl.search = new URLSearchParams({ action: "query", list: "search", srsearch: query, srlimit: "2", format: "json", origin: "*" }).toString();
    const search = await (await fetch(searchUrl, { headers: { "User-Agent": "WTF-Hackathon/1.0" } })).json() as { query?: { search?: Array<{ title: string }> } };
    const titles = search.query?.search?.map((item) => item.title) || [];
    if (!titles.length) continue;
    const pageUrl = new URL("https://en.wikipedia.org/w/api.php");
    pageUrl.search = new URLSearchParams({ action: "query", prop: "extracts|info", exintro: "1", explaintext: "1", inprop: "url", redirects: "1", titles: titles.join("|"), format: "json", origin: "*" }).toString();
    const pages = await (await fetch(pageUrl, { headers: { "User-Agent": "WTF-Hackathon/1.0" } })).json() as { query?: { pages?: Record<string, { title?: string; fullurl?: string; extract?: string }> } };
    for (const page of Object.values(pages.query?.pages || {})) {
      if (!page.title || !page.fullurl || !page.extract || seen.has(page.fullurl)) continue;
      seen.add(page.fullurl);
      sources.push({ title: page.title, url: page.fullurl, publisher: "Wikipedia", extract: page.extract.slice(0, 2400) });
    }
  }
  return sources.slice(0, 5);
}

export function assetUrl(request: Request, key: string) {
  return new URL(`/api/assets/${key}`, request.url).toString();
}

export function toProvenance(asset: StoredAsset, request: Request) {
  return {
    url: assetUrl(request, asset.key),
    sha256: asset.sha256,
    manifest_hash: asset.manifestHash,
    manifest_uri: `b2://${required("B2_BUCKET")}/${asset.key}`,
    verified: true,
  };
}
