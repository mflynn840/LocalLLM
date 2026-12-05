const endpoint = process.env.PROFILE_ENDPOINT || "http://127.0.0.1:8080/v1/chat/completions";
const apiKey = process.env.LLAMA_API_KEY || "";
const model = process.env.MODEL_QUEUE_BACKEND_ALIAS || process.env.LOCAL_MODEL_ALIAS || "qwen4-35b-a3b-heretic";
const contextTokens = Number(process.env.PROFILE_CONTEXT_TOKENS || 0);
const runTag = process.env.PROFILE_TAG || "local-profile";
async function measure(label, prompt, maxTokens) {
  const started = performance.now();
  const response = await fetch(endpoint, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      ...(apiKey ? { authorization: `Bearer ${apiKey}` } : {}),
    },
    body: JSON.stringify({
      model: "local-model",
      messages: [{ role: "user", content: prompt }],
      max_tokens: maxTokens,
      stream: true,
      stream_options: { include_usage: true },
      temperature: 0,
    }),
    signal: AbortSignal.timeout(30 * 60 * 1000),
  });
  if (!response.ok) {
    throw new Error(`${label}: HTTP ${response.status}: ${(await response.text()).slice(0, 1000)}`);
  }
  const firstByte = performance.now();
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffered = "";
  let firstTokenAt = 0;
  let content = "";
  let usage = null;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffered += decoder.decode(value, { stream: true });
    const events = buffered.split("\n\n");
    buffered = events.pop() || "";
    for (const event of events) {
      const line = event.split("\n").find((item) => item.startsWith("data: "));
      if (!line || line === "data: [DONE]") continue;
      const chunk = JSON.parse(line.slice(6));
      if (chunk.usage) usage = chunk.usage;
      const messageDelta = chunk.choices?.[0]?.delta;
      const delta = messageDelta?.content ?? messageDelta?.reasoning ?? messageDelta?.reasoning_content;
      if (typeof delta === "string" && delta.length) {
        if (!firstTokenAt) firstTokenAt = performance.now();
        content += delta;
      }
    }
  }
  const ended = performance.now();
  const firstTokenMs = firstTokenAt ? firstTokenAt - started : ended - started;
  const generationMs = firstTokenAt ? ended - firstTokenAt : 0;
  const promptTokens = usage?.prompt_tokens ?? null;
  const completionTokens = usage?.completion_tokens ?? null;
  return {
    label,
    promptTokens,
    completionTokens,
    timeToFirstTokenMs: Math.round(firstTokenMs),
    prefillTokensPerSecond: promptTokens === null ? null : Number((promptTokens / (firstTokenMs / 1000)).toFixed(2)),
    generationTokensPerSecond: completionTokens === null || generationMs <= 0
      ? null : Number((completionTokens / (generationMs / 1000)).toFixed(2)),
    totalMs: Math.round(ended - started),
    outputCharacters: content.length,
  };
}

const warmup = await measure("warmup", "Reply with one short sentence confirming you are ready.", 12);
const short = await measure("short-prompt", "In one sentence, explain why a queue helps serialize access to a single model server.", 128);
const entries = [];
const initialRecords = contextTokens > 0 ? Math.ceil(contextTokens / 20) : 9000;
for (let i = 1; i <= initialRecords; i += 1) {
  entries.push(`${runTag} record ${String(i).padStart(5, "0")}: The local service reports normal operation across every region.\n`);
}
let long;
let count = entries.length;
while (count >= 1000) {
  try {
    long = await measure("long-prompt", entries.slice(0, count).join(""), 48);
    break;
  } catch (error) {
    if (!/context|too long|maximum|exceed/i.test(String(error))) throw error;
    count = Math.floor(count * 0.98);
  }
}
if (!long) throw new Error("Could not fit a long benchmark prompt within the configured context.");
console.log(JSON.stringify({ model, configuredContextTokens: contextTokens || null, profileTag: runTag, warmup, short, long }, null, 2));
