// The page the bot opens from /goles, /noticias and /jugador. The address says what to show:
// ?equipo=<club id>&ver=goles|noticias|jugador&jugador=<player id>
import { bars, decimal, el, fill, lines, strips, table } from "./charts.js";
import { availability, clubMatches, clubPlayers, contributors, detail, minute, mostAbsences, playerSeason, progress,
  sameSeason, venues } from "./model.js";

// For local work: ?datos=/data/ reads files served next to the page.
const local = ["localhost", "127.0.0.1"].includes(location.hostname)
  && new URLSearchParams(location.search).get("datos");
const DATA = local || "https://raw.githubusercontent.com/joaq-uinv/pl-alerts/main/data/";
const VIEWS = ["goles", "noticias", "jugador"];
const SAVED_CLUB = "equipo";
const $ = (id) => document.getElementById(id);
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

const state = { view: "goles", club: null, match: 0, near: true, goals: null, news: null, clubs: null, matches: [], failed: false,
  players: null, player: null };    // players: null until someone opens that view
let scene = null;           // null until it loads; false if this browser cannot draw it

// Telegram ------------------------------------------------------------------------------------

function connectTelegram() {
  const app = window.Telegram?.WebApp;
  if (!app?.initData && !app?.platform) return;
  const theme = () => {
    document.documentElement.dataset.theme = app.colorScheme;
    const page = getComputedStyle(document.documentElement).getPropertyValue("--page").trim();
    if (app.isVersionAtLeast("6.9")) { app.setHeaderColor(page); app.setBackgroundColor(page); }
  };
  app.ready();
  app.expand();
  if (app.isVersionAtLeast("7.7")) app.disableVerticalSwipes();   // turning the pitch must not close it
  app.onEvent("themeChanged", theme);
  theme();
}

function followTheme() {
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const apply = () => { document.documentElement.dataset.theme = dark.matches ? "dark" : "light"; };
  apply();
  if (!location.hash.includes("tgWebApp")) { dark.addEventListener("change", apply); return; }
  // Loaded only inside Telegram, and without waiting for it: the page works without it.
  const script = el("script", { src: "https://telegram.org/js/telegram-web-app.js" });
  script.addEventListener("load", connectTelegram);
  document.head.append(script);
}

// Goals ---------------------------------------------------------------------------------------

function scorers(goals, extra) {
  const list = el("ul", {}, ...goals.map((g) => el("li", { text: `${g.player} ${minute(g)}`.trim() },
    detail(g) ? el("small", { text: detail(g) }) : null)));
  if (!goals.length) list.append(el("li", { text: "Sin goles" }));
  if (extra.length) {
    list.append(el("li", { class: "loose", text: `FPL también cuenta asistencia de ${extra.join(" y ")}` }));
  }
  return list;
}

function showMatch() {
  const match = state.matches[state.match], club = clubNamed(state.club);
  const step = (text, label, by) => {
    const id = by < 0 ? "previous" : "next";
    const button = el("button", { id, text, "aria-label": label, disabled: !state.matches[state.match + by] });
    button.addEventListener("click", () => {
      pick(state.match + by);
      ($(id).disabled ? $(by < 0 ? "next" : "previous") : $(id)).focus();
    });
    return button;
  };
  const day = new Date(match.kickoff).toLocaleDateString("es-AR", { day: "numeric", month: "numeric" });
  const ours = [el("b", { text: club.name }), match.scored.length, scorers(match.scored, match.extra.scored)];
  const theirs = [el("b", { text: match.rival.name }), match.conceded.length,
    scorers(match.conceded, match.extra.conceded)];
  const [left, right] = match.home ? [ours, theirs] : [theirs, ours];
  $("match").replaceChildren(
    el("nav", { "aria-label": "Cambiar de partido" }, step("‹", "Partido anterior", -1),
      el("span", { text: `Fecha ${match.gameweek}, ${day}, ${match.home ? "local" : "visitante"}` }),
      step("›", "Partido siguiente", 1)),
    el("div", { class: "score" }, left[0], el("strong", { text: `${left[1]}-${right[1]}` }), right[0]),
    el("div", { class: "who" }, left[2], right[2]));
}

function pick(index) {
  if (!state.matches[index]) return;
  state.match = index;
  showMatch();
  if (scene) scene.pick(index);
}

function showGoals() {
  const { goals: data, matches } = state, club = clubNamed(state.club);
  const [home, away] = venues(matches), scored = home.scored + away.scored;
  $("goals-title").textContent = `${club.name}: ${plural(scored, "gol hecho", "goles hechos")}, ${
    plural(home.conceded + away.conceded, "recibido", "recibidos")}`;
  showMatch();

  const venueRows = [["scored", "Hechos"], ["conceded", "Recibidos"]].flatMap(([key, word]) => (
    [home, away].map((v) => ({
      label: `${word} de ${v.home ? "local" : "visitante"}`,
      note: v.played ? `${decimal(v[key] / v.played)} por partido` : "sin partidos",
      values: [v[key]], color: v.home ? "home" : "away",
    }))));
  fill("venues", "De local y de visitante", bars({ rows: venueRows, series: [{ label: "Goles" }] }),
    table(["", "Partidos", "Hechos", "Recibidos"], [home, away].map((v) => (
      [v.home ? "Local" : "Visitante", v.played, v.scored, v.conceded]))));

  const points = progress(data, state.club, matches), last = points.at(-1);
  const gap = last.goals - last.expected;
  fill("expected", Math.abs(gap) < 1 ? "Hace los goles esperados"
    : `Hizo ${decimal(Math.abs(gap))} ${decimal(Math.abs(gap)) === "1" ? "gol" : "goles"} ${gap > 0 ? "más" : "menos"} que los esperados`,
  lines({ points, series: [{ key: "goals", label: "Goles", color: "goals" },
    { key: "expected", label: "Esperados", color: "assists" }] }),
  el("p", { text: "Los goles esperados (xG) miden cuánto valían las chances. Este gráfico no cuenta los goles en contra del rival, que no tienen xG." }),
  table(["Fecha", "Goles", "Esperados"], points.map((p) => [p.gameweek, p.goals, decimal(p.expected)])));

  const players = contributors(data, state.club);
  fill("scorers", "Quiénes hacen los goles", players.length ? [
    el("p", { text: "Tocá un jugador para ver su temporada." }),
    ...bars({ rows: players.map((p) => ({
      label: p.name, values: [p.goals, p.assists],
      onpick: () => { state.player = p.id; open("jugador"); $("tab-jugador").focus({ preventScroll: true }); },
    })),
      series: [{ label: "Goles", color: "goals" }, { label: "Asistencias de FPL", color: "assists" }] }),
    table(["Jugador", "Goles", "Asistencias", "Minutos"],
      players.map((p) => [p.name, p.goals, p.assists, p.minutes])),
  ] : el("p", { text: "Todavía nadie hizo goles ni asistencias." }));

  fill("matches", "Todos los partidos", table(
    ["Fecha", "Rival", "Condición", "Resultado"],
    matches.map((m) => [m.gameweek, m.rival.name, m.home ? "Local" : "Visitante",
      m.home ? `${m.scored.length}-${m.conceded.length}` : `${m.conceded.length}-${m.scored.length}`]), innerWidth >= 860));

  const missing = data.matches.some((m) => !m.complete);
  $("goals-source").textContent = `Datos hasta la fecha ${data.gameweek}, actualizados el ${when(data.changed)}. `
    + "En la cancha, los goles, minutos y asistencias son los oficiales de la Premier League; FPL cuenta más asistencias, por ejemplo por un penal recibido."
    + (missing ? " De algunos partidos todavía faltan los minutos y las asistencias." : "");
  startScene();
}

async function startScene() {
  if (scene) { scene.show(state.matches, state.match); return; }
  if (scene === false || startScene.busy) return;
  startScene.busy = true;
  try {
    const { createScene } = await import("./scene.js");
    const played = new Map();
    for (const m of state.goals.matches) for (const c of [m.home, m.away]) played.set(c, (played.get(c) ?? 0) + 1);
    scene = createScene($("pitch"), {
      slots: Math.max(...played.values()), onpick: pick, onzoom: nameZoom,
    });
    $("controls").hidden = false;
    scene.show(state.matches, state.match);
  } catch (error) {
    console.log("No 3D:", error);
    scene = false;
    $("pitch").className = "off";
    $("pitch").replaceChildren(el("p", { text: "Este dispositivo no pudo abrir la vista 3D. Podés recorrer los partidos con las flechas." }));
    $("controls").hidden = true;
    document.querySelector(".hint").hidden = true;
  }
}

function nameZoom(near) {
  state.near = near;
  $("zoom").textContent = near ? "Ver toda la temporada" : "Acercar al partido";
}

// News ----------------------------------------------------------------------------------------

function people(title, players, label) {
  if (!players.length) return [];
  return [el("h3", { text: title }), el("ul", { class: "people" }, ...players.map((p) => el("li", {},
    el("span", { class: "state", text: label(p) }),
    el("div", {}, el("b", { text: p.name }), `${p.text.charAt(0).toUpperCase()}${p.text.slice(1)}`,
      p.link ? el("div", {}, el("a", { href: p.link, target: "_blank", rel: "noopener", text: "Leer en la web del club" })) : null))))];
}

function showNews() {
  const { news } = state, club = clubNamed(state.club);
  const { involved, out, doubt, warned, fit } = availability(news, state.club);
  $("news-title").textContent = out.length + doubt.length
    ? `${club.name}: ${plural(out.length, "baja", "bajas")} y ${plural(doubt.length, "duda", "dudas")}`
    : `${club.name}: plantel completo`;
  const why = { s: "🟥 Suspendido", i: "✚ Lesionado" };
  fill("absences", `Para la fecha ${news.gameweek}`,
    people("No juegan", out, (p) => why[p.status] ?? "✕ No está"),
    people("En duda", doubt, (p) => (p.chance === null ? "? En duda" : `? ${p.chance}%`)),
    people("Al borde de la suspensión", warned, () => "🟨 Juega"),
    people("Disponibles", fit, () => "✓ Juega"),
    out.length + doubt.length + warned.length + fit.length ? [] : el("p", { text: "FPL no informa lesiones, sanciones ni dudas." }));

  const weighty = [...out, ...doubt].filter((p) => p.involved).sort((a, b) => b.involved - a.involved);
  const lost = weighty.reduce((n, p) => n + p.involved, 0);
  fill("weight", "Cuánto pesan en el ataque", lost ? [
    el("p", { text: `Participaron en ${lost} de los ${involved} goles y asistencias del plantel (${Math.round((lost / involved) * 100)}%).` }),
    ...bars({ rows: weighty.map((p) => ({
      label: p.name, note: out.includes(p) ? "no juega" : "en duda", values: [p.involved], color: "goals",
    })), series: [{ label: "Goles y asistencias" }], most: involved }),
  ] : el("p", { text: out.length + doubt.length ? "Ninguno hizo goles ni asistencias esta temporada."
    : "No falta nadie." }));

  const clubs = mostAbsences(news, state.clubs);
  fill("ranking", "Los equipos con más ausencias",
    el("p", { text: "Tocá un equipo para ver sus noticias." }),
    bars({ rows: clubs.map((c) => ({
      label: c.club.name, values: [c.out, c.doubt], current: c.club.id === state.club && "true",
      onpick: () => { choose(c.club.id); scrollTo({ top: 0 }); },
    })), series: [{ label: "No juegan", color: "plain" }, { label: "En duda", color: "faint" }] }),
    table(["Equipo", "No juegan", "En duda"], clubs.map((c) => [c.club.name, c.out, c.doubt])));
  $("news-source").textContent = `Datos de FPL, con cambios al ${when(news.changed)}.`;
}

// One player ----------------------------------------------------------------------------------

const VERDICTS = {
  "mejor de local": "Rinde mejor de local", "mejor de visitante": "Rinde mejor de visitante",
  parejo: "Rinde parejo de local y de visitante", "pocos minutos": "Pocos minutos para comparar",
};

/** Reads the players' file the first time, and then shows the view if it is still open. */
async function readPlayers() {
  say("Cargando los jugadores…");
  if (readPlayers.busy) return;
  readPlayers.busy = true;
  let failed = false;
  try { state.players = await read("players.json"); } catch { failed = true; }
  readPlayers.busy = false;
  if (state.players && !sameSeason(state.players, state.news)) state.players = null;
  if (state.view !== "jugador") return;
  if (state.players) {
    show();
  } else {
    say(failed ? "No pude leer estos datos. Fijate tu conexión y probá de nuevo."
      : "Los datos de los jugadores todavía no están. Se actualizan cada hora.", readPlayers);
  }
}

function showPlayer() {
  const data = state.players, squad = clubPlayers(data, state.club, state.player);
  const player = state.player === null ? squad[0] : squad.find((p) => p.id === state.player);
  $("player").replaceChildren(...(player ? [] : [el("option", { value: "", text: "Elegí un jugador" })]),
    ...squad.map((p) => el("option", { value: p.id, text: p.name })));
  $("player").value = player?.id ?? "";
  $("player-season").hidden = !player;
  $("player-source").textContent = `Datos de FPL hasta la fecha ${data.gameweek}, actualizados el ${when(data.changed)}. `
    + "Cuentan todos sus partidos de esta temporada en la Premier League, también si jugó en otro club.";
  if (!player) {
    say(state.player === null ? "Todavía no jugó nadie de este equipo."
      : "Todavía no hay partidos de ese jugador en los datos, que se actualizan cada hora.");
    return;
  }
  document.title = player.name;
  const { matches, sides, points, goals, assists } = playerSeason(data, player);
  const did = (m) => `${plural(m.goals, "gol", "goles")} y ${plural(m.assists, "asistencia", "asistencias")}`;
  const series = [{ label: "Goles", color: "goals" }, { label: "Asistencias de FPL", color: "assists" }];
  $("player-title").textContent = `${player.name}: ${did({ goals, assists })}`;

  const rate = (v) => v.per90.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  fill("player-venues", goals + assists ? VERDICTS[player.verdict] : "De local y de visitante",
    bars({ rows: sides.map((v) => ({
      label: v.home ? "Local" : "Visitante", values: [v.goals, v.assists],
      note: v.played ? `${plural(v.played, "partido", "partidos")}, ${rate(v)} cada 90 min` : "sin partidos",
    })), series }),
    table(["", "Partidos", "Goles", "Asistencias", "Minutos", "G+A cada 90 min"], sides.map((v) => (
      [v.home ? "Local" : "Visitante", v.played, v.goals, v.assists, v.minutes, rate(v)]))));

  fill("player-strips", "Partido a partido", strips({ series, rows: sides.map(({ home }) => ({
    label: home ? "De local" : "De visitante",
    matches: matches.filter((m) => m.home === home).map((m) => ({
      order: m.order, gameweek: m.gameweek, values: [m.goals, m.assists],
      said: `Fecha ${m.gameweek}, ${home ? "local" : "visitante"} contra ${m.rival.name}: ${did(m)} en ${m.minutes} min`,
    })),
  })) }), el("p", { text: "Cada bloque es un gol o una asistencia. Abajo, el número de fecha. Tocá un partido para ver el detalle." }));

  const last = points.at(-1), gap = last.done - last.expected;
  fill("player-expected", Math.abs(gap) < 1 ? "Produce lo esperado"
    : `Sumó ${decimal(Math.abs(gap))} ${gap > 0 ? "más" : "menos"} que lo esperado`,
  lines({ points, series: [{ key: "done", label: "G+A", color: "plain" },
    { key: "expected", label: "Esperados", color: "faint" }] }),
  el("p", { text: "Lo esperado (xG + xA) mide cuánto valían sus chances y sus pases. FPL también cuenta asistencias que no salen de un pase, como un penal recibido." }),
  table(["Fecha", "G+A", "Esperados"], points.map((p) => [p.gameweek, p.done, decimal(p.expected)])));

  fill("player-matches", "Todos los partidos", table(
    ["Fecha", "Rival", "Condición", "Goles", "Asist.", "Min."],
    matches.map((m) => [m.gameweek, m.rival.name, m.home ? "Local" : "Visitante", m.goals, m.assists, m.minutes]),
    innerWidth >= 860));
}

// Page ----------------------------------------------------------------------------------------

const clubNamed = (id) => state.clubs.find((c) => c.id === id);
const when = (time) => new Date(time).toLocaleString("es-AR",
  { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });

function say(text, retry = null) {
  $("status").hidden = !text;
  $("status").replaceChildren(text);
  if (retry) {
    const button = el("button", { text: "Reintentar" });
    button.addEventListener("click", retry);
    $("status").append(button);
  }
}

function show() {
  for (const view of VIEWS) {
    const on = view === state.view, tab = $(`tab-${view}`);
    $(view).hidden = true;
    tab.setAttribute("aria-selected", on);
    tab.tabIndex = on ? 0 : -1;
  }
  const url = new URL(location.href);
  url.searchParams.set("equipo", state.club);
  url.searchParams.set("ver", state.view);
  if (state.view === "jugador" && state.player !== null) url.searchParams.set("jugador", state.player);
  else url.searchParams.delete("jugador");
  history.replaceState(null, "", url);
  document.title = `${clubNamed(state.club).name}, ${state.view}`;

  if (state.view === "jugador") {
    if (!state.players) { readPlayers(); return; }
    // The address can name a player who is now at another club.
    const player = state.players.players.find((p) => p.id === state.player);
    if (player && player.club !== state.club) { choose(player.club, player.id); return; }
    say("");
    $("jugador").hidden = false;
    showPlayer();
    return;
  }
  const ready = state.view === "goles" ? state.goals && state.matches.length : state.news;
  if (!ready) {
    say(state.view === "goles" && (state.goals || !state.failed) ? "Todavía no terminó ninguna fecha de esta temporada."
      : "No pude leer estos datos. Fijate tu conexión y probá de nuevo.", state.failed && start);
    return;
  }
  say("");
  $(state.view).hidden = false;
  if (state.view === "goles") showGoals(); else showNews();
}

function choose(club, player = null) {
  state.club = club;
  state.player = player;
  state.matches = state.goals ? clubMatches(state.goals, club) : [];
  state.match = state.matches.length - 1;
  $("club").value = club;
  try { localStorage.setItem(SAVED_CLUB, club); } catch { /* private browsing */ }
  show();
}

async function read(name) {
  const response = await fetch(DATA + name);
  if (response.status === 404) return null;       // not written yet
  if (!response.ok) throw new Error(`${name}: ${response.status}`);
  return response.json();
}

async function start() {
  say("Cargando los datos…");
  const [goals, news] = await Promise.allSettled([read("goals.json"), read("news.json")]);
  state.failed = [goals, news].some((r) => r.status === "rejected");
  state.goals = goals.value ?? null;
  state.news = news.value ?? null;
  if (!sameSeason(state.goals, state.news)) state.goals = null;
  state.clubs = (state.goals ?? state.news)?.clubs;
  if (!state.clubs) {
    say(state.failed ? "No pude leer los datos. Fijate tu conexión y probá de nuevo."
      : "Los datos se escriben cada hora y todavía no están. Probá más tarde.", start);
    return;
  }
  $("club").replaceChildren(...state.clubs.map((c) => el("option", { value: c.id, text: c.name })));
  $("club").disabled = false;
  let saved = null;
  try { saved = localStorage.getItem(SAVED_CLUB); } catch { /* private browsing */ }
  const asked = [new URLSearchParams(location.search).get("equipo"), saved].map(Number).find(
    (id) => clubNamed(id));
  choose(asked ?? state.clubs[0].id, state.player ?? askedPlayer());
}

function askedPlayer() {
  const id = Number(new URLSearchParams(location.search).get("jugador"));
  return Number.isInteger(id) && id > 0 ? id : null;
}

function open(view) {
  state.view = view;
  if (state.clubs) show();
  scrollTo({ top: 0 });
}

const asked = new URLSearchParams(location.search).get("ver");
if (VIEWS.includes(asked)) state.view = asked;
$("club").addEventListener("change", (e) => choose(Number(e.target.value)));
$("player").addEventListener("change", (e) => { state.player = Number(e.target.value); show(); });
for (const view of VIEWS) {
  $(`tab-${view}`).addEventListener("click", () => open(view));
  $(`tab-${view}`).addEventListener("keydown", (e) => {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!by) return;
    const next = $(`tab-${VIEWS.at((VIEWS.indexOf(view) + by) % VIEWS.length)}`);
    next.focus();
    next.click();
  });
}
$("zoom").addEventListener("click", () => scene && scene.zoom(!state.near));
for (const [id, flat] of [["solid", false], ["flat", true]]) {
  $(id).addEventListener("click", () => {
    $("solid").setAttribute("aria-pressed", !flat);
    $("flat").setAttribute("aria-pressed", flat);
    if (scene) scene.flatten(flat);
  });
}
$("pitch").addEventListener("keydown", (e) => {
  const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (by) { e.preventDefault(); pick(state.match + by); }
});
nameZoom(true);
followTheme();
start();
