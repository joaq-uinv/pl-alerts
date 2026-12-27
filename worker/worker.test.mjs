import assert from "node:assert/strict";
import { test } from "node:test";
import worker from "./worker.mjs";

const env = { WEBHOOK_SECRET: "s", CHAT_ID: "7", GITHUB_TOKEN: "t", GITHUB_REPOSITORY: "a/b" };

async function run(update, { secret = "s", status = 204 } = {}) {
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url, ...options });
    return new Response(null, { status });
  };
  const response = await worker.fetch(new Request("https://bot.test", {
    method: "POST",
    headers: { "X-Telegram-Bot-Api-Secret-Token": secret },
    body: JSON.stringify({ update_id: 1, ...update }),
  }), env);
  return { calls, response, text: await response.text() };
}
const message = (fields, id = 7) => ({ message: { chat: { id }, ...fields } });
const app = "https://bot.test/estadisticas/";
const sent = (calls) => JSON.parse(JSON.parse(calls[0].body).inputs.update);

test("starts the workflow with a text message", async () => {
  const { calls, text } = await run(message({ text: "¿y si pongo a Rogers?" }));
  assert.equal(calls[0].url, "https://api.github.com/repos/a/b/actions/workflows/bot.yml/dispatches");
  assert.deepEqual(sent(calls), { id: 1, kind: "text", text: "¿y si pongo a Rogers?", app });
  assert.equal(JSON.parse(text).method, "sendChatAction");
});

test("sends the largest photo, or an image sent as a file", async () => {
  const photo = await run(message({ photo: [{ file_id: "small" }, { file_id: "big" }], caption: "rival" }));
  assert.deepEqual(sent(photo.calls), { id: 1, kind: "photo", file: "big", text: "rival", app });
  const file = await run(message({ document: { file_id: "f", mime_type: "image/png" } }));
  assert.equal(sent(file.calls).file, "f");
});

test("passes on a button and stops its spinner", async () => {
  const { calls, text } = await run({ callback_query: { id: "q", data: "yes:5", message: { chat: { id: 7 } } } });
  assert.deepEqual(sent(calls), { id: 1, kind: "button", data: "yes:5", app });
  assert.deepEqual(JSON.parse(text), { method: "answerCallbackQuery", callback_query_id: "q" });
});

test("ignores strangers and requests without the secret", async () => {
  assert.equal((await run(message({ text: "hi" }, 8))).calls.length, 0);
  const forged = await run(message({ text: "hi" }), { secret: "x" });
  assert.equal(forged.response.status, 403);
  assert.equal(forged.calls.length, 0);
});

test("tells the user when GitHub refuses or the message is not supported", async () => {
  const refused = await run(message({ text: "hi" }), { status: 401 });
  assert.equal(refused.response.status, 200);
  assert.match(JSON.parse(refused.text).text, /401/);
  assert.match(JSON.parse((await run(message({ sticker: {} }))).text).text, /captura/);
});

test("starts the hourly check on schedule, and fails loudly if GitHub refuses", async () => {
  let call;
  globalThis.fetch = async (url, options) => {
    call = { url, ...options };
    return new Response(null, { status: 204 });
  };
  await worker.scheduled({ cron: "11 * * * *" }, env);
  assert.equal(call.url, "https://api.github.com/repos/a/b/actions/workflows/advisor.yml/dispatches");
  assert.equal(call.headers.Authorization, "Bearer t");
  assert.deepEqual(JSON.parse(call.body), { ref: "main" });
  globalThis.fetch = async () => new Response("expired", { status: 401 });
  await assert.rejects(worker.scheduled({}, env), /401/);
});
