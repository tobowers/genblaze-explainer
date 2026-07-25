import { authorizeB2, downloadB2 } from "../../_lib/wtf";

export const runtime = "edge";

export async function GET(_request: Request, context: { params: Promise<{ id: string }> }) {
  try {
    const { id } = await context.params;
    if (!/^[a-f0-9]{12}$/.test(id)) return Response.json({ detail: "Invalid story ID." }, { status: 400 });
    const auth = await authorizeB2();
    const response = await downloadB2(auth, `wtf/${id}/story.json`);
    if (!response.ok) return Response.json({ detail: "This story could not be found." }, { status: 404 });
    return new Response(response.body, { headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=60, s-maxage=300" } });
  } catch (error) {
    console.error("story read failed", error);
    return Response.json({ detail: "This story could not be found." }, { status: 404 });
  }
}
