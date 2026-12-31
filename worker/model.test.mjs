import assert from "node:assert/strict";
import { test } from "node:test";
import { availability, clubMatches, clubPlayers, contributors, detail, letters, minute, mostAbsences, playerSeason,
  progress, sameSeason, venues }
  from "./public/estadisticas/model.js";

const clubs = [{ id: 1, name: "One", short: "ONE" }, { id: 2, name: "Two", short: "TWO" }];
const goal = (player, assist, more) => ({ player, assist, kind: "goal", minute: 10, ...more });
const player = (id, club, goals, assists, minutes = 90) => (
  { id, club, home: { goals, assists, minutes }, away: { goals: 0, assists: 0, minutes: 0 } });
const data = {
  clubs, names: { 10: "Ana", 11: "Bea", 20: "Cora" },
  matches: [
    { gameweek: 1, home: 1, away: 2, complete: true, fpl_assists: { home: [11, 11, 10], away: [] },
      goals: { home: [goal(10, 11), goal(10, null, { kind: "penalty" }), goal(20, null, { kind: "own" })], away: [] } },
    { gameweek: 2, home: 2, away: 1, complete: false, fpl_assists: { home: [20], away: [] },
      goals: { home: [{ player: 20, kind: "goal" }], away: [] } }],
  xg: { 1: { 1: 0.71, 2: 0.4 } },
  players: [player(10, 1, 2, 1), player(11, 1, 1, 2, 80), player(12, 1, 0, 0), player(20, 2, 1, 0)],
};

test("a match is seen from the chosen club, home or away", () => {
  const [first, second] = clubMatches(data, 1);
  assert.deepEqual([first.home, first.rival.name, first.scored.length, first.conceded.length], [true, "Two", 3, 0]);
  assert.deepEqual([second.home, second.scored.length, second.conceded.length], [false, 0, 1]);
  assert.deepEqual(venues([first, second]), [
    { home: true, played: 1, scored: 3, conceded: 0 }, { home: false, played: 1, scored: 0, conceded: 1 }]);
});

test("each goal says who assisted, or why nobody did, or nothing if it is not known", () => {
  const [first, second] = clubMatches(data, 1);
  assert.deepEqual(first.scored.map(detail), ["asist. Bea", "de penal", "en contra"]);
  assert.equal(detail(goal(10, null)), "sin asistencia");
  assert.equal(detail(second.conceded[0]), "");
  assert.deepEqual([minute(goal(1, null)), minute({ minute: 45, added: 2 }), minute({})], ["10′", "45+2′", ""]);
});

test("last season's goals do not go with this season's news", () => {
  const [old, now] = [{ season: "2026-27" }, { season: "2027-28" }];
  assert.deepEqual([sameSeason(old, now), sameSeason(now, now), sameSeason(old, null)], [false, true, true]);
});

test("a small cube always has letters", () => {
  assert.deepEqual(["N.Jackson", "Bruno G.", "Kroupi.Jr", "Tóth.A", "O'Reilly", "Li"].map(letters),
    ["JAC", "BRU", "KRO", "TÓT", "ORE", "LI"]);
});

test("assists that only FPL counts are listed apart, and only when the official ones are known", () => {
  const [first, second] = clubMatches(data, 1);
  assert.deepEqual(first.extra, { scored: ["Bea", "Ana"], conceded: [] });
  assert.deepEqual(second.extra, { scored: [], conceded: [] });
});

test("goals and expected goals add up over the gameweeks, without own goals", () => {
  assert.deepEqual(progress(data, 1, clubMatches(data, 1)), [
    { gameweek: 1, goals: 2, expected: 0.71 }, { gameweek: 2, goals: 2, expected: 1.11 }]);
  assert.equal(progress(data, 2, clubMatches(data, 2)).at(-1).expected, 0);
});

test("players go by goals plus assists, then goals, and without those who have none", () => {
  assert.deepEqual(contributors(data, 1).map((p) => p.name), ["Ana", "Bea"]);
});

test("absences are out, in doubt or one booking from a ban, and rank the clubs", () => {
  const p = (name, chance) => ({ name, chance, involved: 1 });
  const news = { clubs: [
    { id: 1, involved: 5, players: [p("a", 75), p("b", null), { ...p("c", 100), booked: true }, p("e", 100)] },
    { id: 2, involved: 5, players: [p("d", 0)] }] };
  const one = availability(news, 1);
  assert.deepEqual([one.out, one.doubt, one.warned, one.fit].map((g) => g.map((x) => x.name)), [[], ["a", "b"], ["c"], ["e"]]);
  assert.deepEqual(mostAbsences(news, clubs).map((c) => [c.club.id, c.out, c.doubt]), [[2, 1, 0], [1, 0, 2]]);
  assert.equal(availability(news, 99).involved, 0);
});

test("a player's season splits by venue and adds up against what was expected", () => {
  const ana = { id: 10, name: "Ana", club: 1, expected: { 1: 0.7, 3: 0.4 },
    matches: [[1, 2, 1, 1, 1, 90], [3, 2, 0, 0, 1, 45], [3, 2, 1, 0, 0, 45]] };
  const all = { clubs, players: [{ ...ana, id: 11, name: "Bea", matches: [] }, ana, { ...ana, club: 2 },
    { ...ana, id: 12, name: "Old", left: true, matches: [] }] };
  assert.deepEqual(clubPlayers(all, 1).map((p) => p.name), ["Ana", "Bea"]);
  assert.deepEqual(clubPlayers(all, 1, 12).map((p) => p.name), ["Ana", "Bea", "Old"]);
  const { sides, points, goals, assists, matches } = playerSeason(all, ana);
  assert.deepEqual([goals, assists, matches[1].rival.name, matches[1].home], [1, 2, "Two", false]);
  assert.deepEqual(sides, [{ home: true, played: 2, goals: 1, assists: 1, minutes: 135, per90: 180 / 135 },
    { home: false, played: 1, goals: 0, assists: 1, minutes: 45, per90: 2 }]);
  assert.deepEqual(points, [{ gameweek: 1, done: 2, expected: 0.7 }, { gameweek: 3, done: 3, expected: 1.1 }]);
});
