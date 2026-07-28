import assert from "node:assert/strict";
import test from "node:test";

async function render() {
  const workerUrl = new URL("../dist/server/index.js", import.meta.url);
  workerUrl.searchParams.set("test", `${process.pid}-${Date.now()}`);
  const { default: worker } = await import(workerUrl.href);
  return worker.fetch(new Request("http://localhost/", { headers: { accept: "text/html" } }), {
    ASSETS: { fetch: async () => new Response("Not found", { status: 404 }) },
  }, { waitUntil() {}, passThroughOnException() {} });
}

test("server-renders the WTF application shell", async () => {
  const response = await render();
  assert.equal(response.status, 200);
  const html = await response.text();
  assert.match(html, /WTF — What&#x27;s This From\?/i);
  assert.match(html, /Everything/);
  assert.match(html, /SNAP IT\. KNOW ITS STORY\./i);
  assert.match(html, /See a finished story/i);
  assert.match(html, /story=d83fa6aad669/i);
  assert.doesNotMatch(html, /codex-preview|react-loading-skeleton/i);
});
