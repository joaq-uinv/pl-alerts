# Alertas de la Premier League

Al terminar cada fecha, manda por Telegram el top 5 acumulado de la temporada:
equipos más goleadores, equipos más goleados, goles, asistencias y G+A.

## Puesta en marcha

1. En Telegram, hablale a **@BotFather**, mandá `/newbot` y guardá el token.
2. Mandale cualquier mensaje a tu bot nuevo (si no, no puede escribirte).
3. Abrí `https://api.telegram.org/bot<TOKEN>/getUpdates` y copiá el número de `"chat":{"id":...}`.
4. Subí esta carpeta a un repositorio de GitHub (puede ser privado).
5. En el repo: **Settings → Secrets and variables → Actions**, creá
   `TELEGRAM_TOKEN` y `TELEGRAM_CHAT_ID`. Nunca pongas el token en el código.
6. En **Actions → Alertas Premier League → Run workflow**, hacé la primera ejecución.

Después corre solo cada 3 horas y avisa una vez por fecha.

## Uso local

    python3 alertas.py --ver      # muestra el mensaje sin enviarlo
    python3 alertas.py --forzar   # lo envía aunque ya se haya avisado
    python3 -m pytest             # tests

## A tener en cuenta

- La API de FPL no está documentada y algunas asistencias pueden diferir de las oficiales.
- En repos públicos, GitHub pausa las tareas programadas tras 60 días sin actividad.
  Al empezar una temporada, revisá en Actions que siga habilitada.
