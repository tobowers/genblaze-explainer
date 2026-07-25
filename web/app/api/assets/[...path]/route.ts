import { authorizeB2, downloadB2 } from "../../_lib/wtf";

export const runtime = "edge";

export async function GET(_request: Request, context: { params: Promise<{ path: string[] }> }) {
  try {
    const { path } = await context.params;
    const key = path.join("/");
    if (!/^wtf\/[a-f0-9]{12}\/[A-Za-z0-9._-]+$/.test(key)) return new Response("Not found", { status: 404 });
    const auth = await authorizeB2();
    const response = await downloadB2(auth, key);
    if (!response.ok) return new Response("Not found", { status: 404 });
    const headers = new Headers();
    headers.set("Content-Type", response.headers.get("Content-Type") || "application/octet-stream");
    headers.set("Cache-Control", "public, max-age=31536000, immutable");
    headers.set("Accept-Ranges", "bytes");
    return new Response(response.body, { status: response.status, headers });
  } catch (error) {
    console.error("asset read failed", error);
    return new Response("Not found", { status: 404 });
  }
}
