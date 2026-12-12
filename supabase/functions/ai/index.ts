import { createClient } from "jsr:@supabase/supabase-js@2";
const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "authorization, apikey, content-type" };
const json = (b: unknown, s = 200) => new Response(JSON.stringify(b), { status: s, headers: { ...cors, "Content-Type": "application/json" } });
const DAILY_LIMIT = 20;
const PROMPTS: Record<string, (o: string) => string> = {
  summarize: (o) => `Summarize the following document. Style: ${o || "short"}. Output Markdown only.`,
  translate: (o) => `Translate the following document into ${o || "English"}. Keep structure. Output only the translation.`,
  markdown: () => `Convert the following text into clean Markdown (headings, lists, tables). Output only Markdown.`,
};
Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_ANON_KEY")!,
    { global: { headers: { Authorization: req.headers.get("Authorization") ?? "" } } });
  const { data: { user } } = await sb.auth.getUser();
  if (!user) return json({ error: "Not signed in" }, 401);
  const since = new Date(); since.setUTCHours(0, 0, 0, 0);
  const { count } = await sb.from("ai_usage").select("id", { count: "exact", head: true }).gte("created_at", since.toISOString());
  if ((count ?? 0) >= DAILY_LIMIT) return json({ error: `Daily AI limit reached (${DAILY_LIMIT})` }, 429);
  const { task, text, option } = await req.json();
  if (!PROMPTS[task] || !text) return json({ error: "Bad request" }, 400);
  const r = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "x-api-key": Deno.env.get("ANTHROPIC_API_KEY")!, "anthropic-version": "2023-06-01", "content-type": "application/json" },
    body: JSON.stringify({ model: "claude-sonnet-5-5", max_tokens: 4000,
      messages: [{ role: "user", content: PROMPTS[task](option) + "\n\n---\n" + String(text).slice(0, 60000) }] }),
  });
  const d = await r.json();
  if (!r.ok) return json({ error: d?.error?.message ?? "AI error" }, 502);
  await sb.from("ai_usage").insert({ task });
  return json({ result: d.content.map((c: { text?: string }) => c.text ?? "").join("") });
});
