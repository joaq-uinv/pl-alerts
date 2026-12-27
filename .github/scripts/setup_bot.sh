#!/usr/bin/env bash
# Deploy the Cloudflare worker and point the Telegram bot at it. Safe to run again.
set -euo pipefail

missing=()
for name in TELEGRAM_TOKEN TELEGRAM_CHAT_ID ANTHROPIC_API_KEY BOT_GITHUB_TOKEN \
            CLOUDFLARE_API_TOKEN CLOUDFLARE_ACCOUNT_ID; do
  if [ -z "${!name:-}" ]; then missing+=("$name"); fi
done
if [ ${#missing[@]} -gt 0 ]; then
  echo "::error::Missing repository secrets: ${missing[*]}"
  exit 1
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
WEBHOOK_SECRET=$(openssl rand -hex 32)     # new each time; only the worker and Telegram know it
echo "::add-mask::$WEBHOOK_SECRET"
export WEBHOOK_SECRET
jq -n '{WEBHOOK_SECRET: env.WEBHOOK_SECRET, CHAT_ID: env.TELEGRAM_CHAT_ID,
        GITHUB_TOKEN: env.BOT_GITHUB_TOKEN, GITHUB_REPOSITORY: env.GITHUB_REPOSITORY}' \
  > "$work/secrets.json"

WRANGLER_OUTPUT_FILE_PATH="$work/deploy.ndjson" npx --yes wrangler@4.177.0 deploy \
  --config worker/wrangler.toml --secrets-file "$work/secrets.json"
url=$(jq -r 'select(.type == "deploy") | first(.targets[] | select(contains("workers.dev"))) // empty' "$work/deploy.ndjson")
if [ -z "$url" ]; then
  echo "::error::Cloudflare gave no address for the worker."
  exit 1
fi
case $url in https://*) ;; *) url="https://$url" ;; esac

telegram() {
  curl -sS --fail-with-body "https://api.telegram.org/bot$TELEGRAM_TOKEN/$1" \
    -H "Content-Type: application/json" -d @- > /dev/null
}
jq -n --arg url "$url" '{url: $url, secret_token: env.WEBHOOK_SECRET, drop_pending_updates: true,
  max_connections: 1, allowed_updates: ["message", "callback_query"]}' | telegram setWebhook
if [[ $TELEGRAM_CHAT_ID != -* ]]; then      # groups cannot have this button
  jq -n --arg url "$url/estadisticas/" '{chat_id: env.TELEGRAM_CHAT_ID,
    menu_button: {type: "web_app", text: "Gráficos", web_app: {url: $url}}}' | telegram setChatMenuButton
fi
jq -n '{chat_id: env.TELEGRAM_CHAT_ID, text: "✅ Ya te escucho. Mandame /ayuda para empezar."}' \
  | telegram sendMessage
echo "Done: $url"
