import { get, post } from "./api.js";
import { Board } from "./board.js";
import { Balance, Panel } from "./panels.js";
import { NORMAL, announce, showPly } from "./show.js";

const byId = (id) => document.getElementById(id);
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const BUTTON = { replay: "Watch", watch: "Start", play: "New game" };
const TALK_EVERY = 3;

const view = {
  board: new Board(byId("board"), (square) => onSquare(square)),
  left: new Panel(byId("left")),
  right: new Panel(byId("right")),
  balance: new Balance(byId("balance")),
};
let mode = "replay";
let running = null; // AbortController of whatever is being played
let human = null; // the visitor's game against Jev
let roster = [];
let games = [];

function say(text, isError = false) {
  byId("status").textContent = text;
  byId("status").classList.toggle("error", isError);
}

function reset(opponent, about, hasNumbers = true) {
  running?.abort();
  running = new AbortController();
  human = null;
  view.left.reset();
  view.right.reset();
  view.right.introduce(opponent, about, hasNumbers);
  view.balance.hide();
  view.board.clearArrows();
  view.board.clearStamps();
  view.board.holder.classList.remove("playing");
  say("");
  return running.signal;
}

const slm = (key) => roster.find((player) => player.key === key);
const aboutSlm = (player) => `A chatbot. ${player.params} parameters, by ${player.maker}, running on this computer.`;

// ---- saved games

async function replay(id) {
  const game = await get(`games/${id}`);
  const signal = reset(game.opponentName, aboutSlm(slm(game.opponent)));
  view.board.flip(game.white !== "jev");
  view.board.show(game.start);
  view.balance.start(game.opponentName);
  for (const ply of game.plies) await showPly(view, ply, ply.fen, NORMAL, signal);
  say(announce(game.result, game.reason, game.white === "jev", game.opponentName));
}

// ---- live match

async function watch(key) {
  const player = slm(key);
  const signal = reset(player.name, aboutSlm(player));
  view.board.flip(false);
  view.board.show(START);
  const moves = [];
  let turn = 0;
  let position = { result: null };
  while (!position.result) {
    const mover = turn % 2 === 0 ? "jev" : key;
    if (turn === 1) say(`Loading ${player.name}. The first move can take a minute.`);
    const answer = await post("move", { player: mover, moves }, signal);
    say("");
    position = answer.position;
    moves.push(answer.ply.uci);
    await showPly(view, { ...answer.ply, by: mover === "jev" ? "jev" : "slm" }, position.fen, NORMAL, signal);
    if (mover !== "jev" && turn % (2 * TALK_EVERY) === 1 && !position.result) {
      const { line } = await post("talk", { player: key, moves }, signal);
      await view.right.say(line, signal);
    }
    turn += 1;
  }
  say(announce(position.result, position.reason, true, player.name));
}

// ---- the visitor against Jev

async function play() {
  const signal = reset("You", "Click a piece, then where it goes. Pawns turn into queens.", false);
  human = { moves: [], position: await post("position", { moves: [] }, signal), picked: null, busy: false, signal };
  view.board.flip(false);
  view.board.show(START);
  view.board.holder.classList.add("playing");
  say("You are White. Your move.");
}

const legalFrom = (square) => Object.keys(human.position.legal).filter((uci) => uci.startsWith(square));

async function humanMove(uci) {
  const game = human;
  game.busy = true;
  game.picked = null;
  const made = { by: "slm", uci, san: game.position.legal[uci], ms: 0, options: [] };
  game.moves.push(uci);
  game.position = await post("position", { moves: game.moves }, game.signal);
  await showPly(view, made, game.position.fen, { ...NORMAL, hold: 0 }, game.signal);
  await (game.position.result ? endOfTurn(game) : jevReplies());
}

async function jevReplies() {
  const game = human;
  game.busy = true;
  say("Jev is choosing.");
  const answer = await post("move", { player: "jev", moves: game.moves }, game.signal);
  game.moves.push(answer.ply.uci);
  game.position = answer.position;
  await showPly(view, { ...answer.ply, by: "jev" }, answer.position.fen, { ...NORMAL, hold: 0 }, game.signal);
  endOfTurn(game);
}

function endOfTurn(game) {
  const { result, reason } = game.position;
  say(result ? announce(result, reason, false, "You") : "Your move.");
  game.busy = false;
}

function onSquare(square) {
  if (!human || human.busy || human.position.result) return;
  if (human.position.turn !== "white") { // Jev's last answer failed, so a click asks again
    run(jevReplies);
    return;
  }
  const chosen = human.picked && legalFrom(human.picked).filter((uci) => uci.slice(2, 4) === square);
  if (chosen?.length) {
    run(() => humanMove(chosen.find((uci) => uci.endsWith("q")) ?? chosen[0]));
    return;
  }
  const targets = legalFrom(square);
  human.picked = targets.length ? square : null;
  view.board.mark(targets.length ? [square] : [], "picked");
  view.board.addTargets([...new Set(targets.map((uci) => uci.slice(2, 4)))]);
}

// ---- controls

async function run(job) {
  try {
    await job();
  } catch (error) {
    if (error.name === "AbortError") return;
    if (human) human.busy = false;
    const canRetry = human && human.position?.turn !== "white";
    say(canRetry ? `${error.message} Click the board to ask Jev again.` : error.message, true);
  }
}

function fillChoices() {
  const options = mode === "replay"
    ? games.map((game) => [game.id, game.title])
    : roster.filter((player) => player.key !== "jev").map((player) => [player.key, player.ready ? player.name : `${player.name} (not installed)`, !player.ready]);
  byId("choice").replaceChildren(...options.map(([value, label, disabled = false]) => {
    const option = new Option(label, value);
    option.disabled = disabled;
    return option;
  }));
  byId("choice").hidden = mode === "play";
  byId("go").textContent = BUTTON[mode];
  byId("go").disabled = mode !== "play" && options.length === 0;
}

const start = () => {
  const { value } = byId("choice");
  run(() => (mode === "play" ? play() : mode === "watch" ? watch(value) : replay(value)));
};

document.querySelectorAll("[data-mode]").forEach((button) => button.addEventListener("click", () => {
  mode = button.dataset.mode;
  document.querySelectorAll("[data-mode]").forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
  fillChoices();
  if (mode === "play") start();
}));
byId("go").addEventListener("click", start);

run(async () => {
  view.board.show(START);
  [roster, games] = await Promise.all([get("players"), get("games")]);
  games = games.filter((game) => slm(game.opponent)); // matches against the test scripts are not shown
  const first = slm(games[0]?.opponent) ?? roster[1];
  view.right.introduce(first.name, aboutSlm(first));
  fillChoices();
  if (!games.length) say("No saved games yet. Pick Live match, or Play Jev.");
  else if (!matchMedia("(prefers-reduced-motion: reduce)").matches) start();
});
