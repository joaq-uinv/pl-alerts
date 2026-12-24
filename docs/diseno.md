# Diseño: alertas de la Premier League

**Para qué:** recibir un resumen por Telegram al terminar cada fecha, sin servidor propio.

**Mensaje:** top 5 acumulado de la temporada de equipos más goleadores, equipos más
goleados, goles, asistencias y G+A. Entre paréntesis, lo sumado en esa fecha.

**Reglas**
- Se avisa cuando FPL marca la fecha como `finished` y `data_checked`.
- `estado.json` guarda la última fecha avisada. Si se perdieron varias, se avisa solo la última.
- Todo se calcula desde los partidos terminados hasta esa fecha, así un partido
  de la fecha siguiente nunca se mezcla en el resumen.
- Un partido postergado cuenta en la fecha a la que FPL lo reasigna.
- El estado se guarda solo si el envío salió bien.

**Enfoques considerados**
- FPL + Telegram + GitHub Actions (elegido): gratis y sin clave de datos.
- football-data.org: con clave; puede omitir asistidores sin goles.
- WhatsApp: exige cuenta de empresa y plantillas.

**Fuera de alcance:** otros canales, otras ligas, avisos en vivo.
