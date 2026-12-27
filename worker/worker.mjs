// Receives Telegram messages and starts the "Telegram Bot" workflow on GitHub. Every hour it
// also starts "H2H Advisor", because GitHub skips most of its own scheduled runs.
// Secrets, set by the "Set Up Telegram Bot" workflow: WEBHOOK_SECRET, CHAT_ID,
// GITHUB_TOKEN and GITHUB_REPOSITORY.
// Cloudflare serves the files in public/ by itself: the charts never reach this code.

// A webhook can answer with one Telegram call, so this worker needs no bot token.
const call = (method, body) => Response.json({ method, ...body });
const say = (chat_id, text) => call("sendMessage", { chat_id, text });

export function simplify(update) {
  const id = update.update_id;
  if (update.callback_query) {
    return { id, kind: "button", data: update.callback_query.data };
  }
  const message = update.message;
  const image = message.photo?.at(-1) // the last size is the largest
    ?? (message.document?.mime_type?.startsWith("image/") ? message.document : null);
  if (image) return { id, kind: "photo", file: image.file_id, text: message.caption ?? "" };
  if (message.text) return { id, kind: "text", text: message.text };
  return null;
}

/** Where the charts are, for the bot to link: next to this worker. */
const charts = (request) => new URL("/estadisticas/", request.url).href;

const start = (env, workflow, inputs) => fetch(
  `https://api.github.com/repos/${env.GITHUB_REPOSITORY}/actions/workflows/${workflow}/dispatches`,
  {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "pl-alerts-bot",
    },
    body: JSON.stringify({ ref: "main", inputs }),
  },
);

export default {
  async scheduled(controller, env) {
    const started = await start(env, "advisor.yml");
    if (!started.ok) throw new Error(`GitHub answered ${started.status}: ${await started.text()}`);
  },

  async fetch(request, env) {
    if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) {
      return new Response("Forbidden", { status: 403 });
    }
    const update = await request.json();
    const chat = (update.message ?? update.callback_query?.message)?.chat.id;
    if (String(chat) !== env.CHAT_ID) return new Response("Ignored");

    const simple = simplify(update);
    if (!simple) return say(chat, "Mandame texto o una captura de pantalla.");

    const started = await start(env, "bot.yml", {
      update: JSON.stringify({ ...simple, app: charts(request) }),
    });
    if (!started.ok) {
      console.log("GitHub answered", started.status, await started.text());
      return say(chat, `⚠️ No pude arrancar en GitHub (error ${started.status}). `
        + "Si es 401 o 403, puede haber vencido BOT_GITHUB_TOKEN.");
    }
    return simple.kind === "button"
      ? call("answerCallbackQuery", { callback_query_id: update.callback_query.id })
      : call("sendChatAction", { chat_id: chat, action: "typing" });
  },
};
