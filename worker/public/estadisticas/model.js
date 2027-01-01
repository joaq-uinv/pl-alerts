// Turns data/goals.json and data/news.json into what each chart shows. No page here, so Node can
// test it. docs/data-files.md describes both files.

const sum = (list, value) => list.reduce((total, x) => total + value(x), 0);
const other = { home: "away", away: "home" };

/** The entries of `all` left after taking out each of `some` once. */
function without(all, some) {
  const left = [...all];
  for (const x of some) {
    const at = left.indexOf(x);
    if (at >= 0) left.splice(at, 1);
  }
  return left;
}

/** Between seasons the goals file is still the last one's, and FPL gives clubs new ids. */
export const sameSeason = (goals, news) => !news?.season || goals?.season === news.season;

/** A club's matches in order, seen from its side. */
export function clubMatches(data, club) {
  const byId = new Map(data.clubs.map((c) => [c.id, c]));
  const name = (id) => data.names[id] ?? "Otro jugador";
  return data.matches.filter((m) => m.home === club || m.away === club).map((m) => {
    const side = m.home === club ? "home" : "away";
    const goals = (s) => m.goals[s].map((g) => ({
      ...g, player: name(g.player),
      assist: g.assist ? name(g.assist) : g.assist,     // null: nobody; undefined: not known
    }));
    // Only FPL counts these, such as for winning a penalty.
    const extra = (s) => (m.complete
      ? without(m.fpl_assists[s], m.goals[s].map((g) => g.assist)).map(name) : []);
    return {
      gameweek: m.gameweek, kickoff: m.kickoff, home: side === "home", rival: byId.get(m[other[side]]),
      scored: goals(side), conceded: goals(other[side]),
      extra: { scored: extra(side), conceded: extra(other[side]) },
    };
  });
}

/** Three letters for a small cube, from the longest part: "N.Jackson", "Bruno G.", "Kroupi.Jr". */
export function letters(name) {
  const parts = name.split(".").map((part) => part.replace(/[^\p{L}]/gu, ""));
  return parts.reduce((a, b) => (b.length > a.length ? b : a)).slice(0, 3).toUpperCase();
}

/** What the second line of a goal says. Empty when it is not known. */
export function detail({ kind, assist }) {
  if (kind === "own") return "en contra";
  if (assist) return `asist. ${assist}`;
  if (kind === "penalty") return "de penal";
  return assist === null ? "sin asistencia" : "";
}

export const minute = (goal) => (goal.minute === undefined ? ""
  : `${goal.minute}${goal.added ? `+${goal.added}` : ""}′`);

export function venues(matches) {
  return [true, false].map((home) => {
    const played = matches.filter((m) => m.home === home);
    return {
      home, played: played.length,
      scored: sum(played, (m) => m.scored.length), conceded: sum(played, (m) => m.conceded.length),
    };
  });
}

/** Goals and expected goals added up, gameweek by gameweek. Without own goals, which have no xG. */
export function progress(data, club, matches) {
  const xg = data.xg[club] ?? {};
  let goals = 0, expected = 0;
  return [...new Set(matches.map((m) => m.gameweek))].sort((a, b) => a - b).map((gameweek) => {
    goals += sum(matches.filter((m) => m.gameweek === gameweek),
      (m) => m.scored.filter((g) => g.kind !== "own").length);
    expected += xg[gameweek] ?? 0;
    return { gameweek, goals, expected: Math.round(expected * 100) / 100 };
  });
}

/** Who scored or assisted the most, with FPL's assists as in the chat. */
export function contributors(data, club, limit = 10) {
  return data.players.filter((p) => p.club === club).map((p) => ({
    id: p.id, name: data.names[p.id],
    goals: p.home.goals + p.away.goals, assists: p.home.assists + p.away.assists,
    minutes: p.home.minutes + p.away.minutes,
  })).filter((p) => p.goals + p.assists)
    .sort((a, b) => b.goals + b.assists - a.goals - a.assists || b.goals - a.goals
      || a.minutes - b.minutes)
    .slice(0, limit);
}

/** A club's players who played, most goals and assists first. Those who left, only if `asked`. */
export function clubPlayers(data, club, asked) {
  const total = (p) => sum(p.matches, (m) => m[3] + m[4]);
  return data.players.filter((p) => p.club === club && (!p.left || p.id === asked))
    .sort((a, b) => total(b) - total(a) || a.name.localeCompare(b.name));
}

/** A player's matches with names, their sums at each venue, and G+A against what was expected. */
export function playerSeason(data, player) {
  const byId = new Map(data.clubs.map((c) => [c.id, c]));
  const matches = player.matches.map(([gameweek, rival, home, goals, assists, minutes], order) => (
    { order, gameweek, rival: byId.get(rival), home: home === 1, goals, assists, minutes }));
  const total = (list) => ({
    played: list.length, goals: sum(list, (m) => m.goals), assists: sum(list, (m) => m.assists),
    minutes: sum(list, (m) => m.minutes),
  });
  const sides = [true, false].map((home) => {
    const at = total(matches.filter((m) => m.home === home));
    return { home, ...at, per90: at.minutes ? (90 * (at.goals + at.assists)) / at.minutes : 0 };
  });
  let done = 0, expected = 0;
  const points = [...new Set(matches.map((m) => m.gameweek))].map((gameweek) => {
    done += sum(matches.filter((m) => m.gameweek === gameweek), (m) => m.goals + m.assists);
    expected += player.expected[gameweek] ?? 0;
    return { gameweek, done, expected: Math.round(expected * 100) / 100 };
  });
  return { matches, sides, points, ...total(matches) };
}

/** A club's news in groups: out, in doubt, and available, some of them one booking from a ban. */
export function availability(news, club) {
  const { involved, players } = news.clubs.find((c) => c.id === club) ?? { involved: 0, players: [] };
  const out = players.filter((p) => p.chance === 0);
  const fit = players.filter((p) => p.chance === 100);
  return {
    involved, out, doubt: players.filter((p) => !out.includes(p) && !fit.includes(p)),
    warned: fit.filter((p) => p.booked), fit: fit.filter((p) => !p.booked),
  };
}

/** Every club by how many players it is missing. */
export function mostAbsences(news, clubs) {
  return clubs.map((club) => {
    const { out, doubt } = availability(news, club.id);
    return { club, out: out.length, doubt: doubt.length };
  }).sort((a, b) => b.out - a.out || b.doubt - a.doubt || a.club.name.localeCompare(b.club.name));
}
