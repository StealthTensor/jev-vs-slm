// The 4:5 clip. Every number and quote on screen comes from the saved results, never typed in here.
import { get } from "../api.js";
import { Board } from "../board.js";
import { advance, goManual, sleep } from "../clock.js";
import { REASONS } from "../show.js";
import { playChange, playScore, playWhy, prepareChange, prepareScore, prepareWhy } from "./endings.js";
import { finish, playMatch, prepareMatch, setUp } from "./match.js";
import { byId } from "./parts.js";
import { playVersus, prepareVersus } from "./versus.js";

const query = new URLSearchParams(location.search);
const PICTURES_MS = 400; // real time for the browser to load the chess pieces before frame one

async function run() {
  const [game, games, quality] = await Promise.all([get(`games/${query.get("game")}`), get("games"), get("quality")]);
  if (!game.lesson?.isSteady) throw new Error("run scripts.lesson first; the small model must give a steady answer");
  await document.fonts.ready;
  const holder = byId("game").querySelector(".holder");
  const board = new Board(holder.querySelector(".board"));
  const match = prepareMatch(game, board);
  const opener = prepareVersus(game);
  const score = prepareScore(games, game);
  const why = prepareWhy(game);
  const change = prepareChange(quality, game, query.has("draft"));
  await new Promise((resolve) => setTimeout(resolve, PICTURES_MS));
  if (query.has("record")) {
    goManual();
    window.advanceClip = advance;
  }
  opener.root.classList.add("on");
  document.body.dataset.ready = "yes";

  byId("game").classList.add("on");
  const revealSquares = await playVersus(opener, holder, board);
  const [start] = game.openingFens;
  const ready = Promise.all([revealSquares(), setUp(match, start, { moves: game.opening, fens: game.openingFens })]);
  opener.root.classList.remove("on");
  await ready;
  await sleep(150);
  await playMatch(match, game);
  await finish(match, game, REASONS[game.reason] ?? game.reason);
  await playScore(score, match, game.id);
  await playWhy(why, score);
  await playChange(change, why.root);
  document.body.dataset.done = "yes";
}

run().catch((error) => { document.body.dataset.failed = error.message; throw error; });
