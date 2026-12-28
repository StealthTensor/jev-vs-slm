// The game itself: the opening at speed, then every move, with the camera close on the moments that decide it.
import { readFen } from "../board.js";
import { easeIn, easeInOut, easeOut, sleep, stagger, tween } from "../clock.js";
import { byId, mix, setKing } from "./parts.js";

const FULL = [0, 0, 800];
const LONG_GAME = 24; // beyond this many moves, unremarkable ones flash by
const QUICK_TOTAL_MS = 6000;
const PIECE_NAMES = { q: "QUEEN", r: "ROOK" };

export function prepareMatch(game, board) {
  const root = byId("game");
  const jevIsWhite = game.white === "jev";
  const shade = (isWhite) => (isWhite ? "dark" : "light"); // each king on a square it stands out against
  const [top, bottom] = [root.querySelector(".player.top"), root.querySelector(".player.bottom")];
  setKing(top.querySelector(".chip"), !jevIsWhite);
  setKing(bottom.querySelector(".chip"), jevIsWhite);
  top.querySelector(".chip").classList.add(shade(!jevIsWhite));
  bottom.querySelector(".chip").classList.add(shade(jevIsWhite));
  top.querySelector("h2").textContent = game.opponentName;
  top.querySelector(".about").textContent = "a chatbot on my laptop";
  bottom.querySelector(".about").textContent = "doesn’t chat, only picks";
  bottom.querySelector(".odds b").textContent = "50%";
  [top, bottom].forEach((panel) => { panel.style.opacity = 0; });
  board.flip(!jevIsWhite);
  return {
    root, board, top, bottom, view: FULL, share: 0.5, options: bottom.querySelector(".options"),
    speech: top.querySelector(".speech"), odds: bottom.querySelector(".odds b"), banner: root.querySelector(".banner"),
  };
}

async function camera(match, to, ms) {
  const from = match.view;
  match.view = to;
  await tween(ms, (t) => {
    const [x, y, size] = from.map((value, index) => mix(value, to[index], t));
    match.board.svg.setAttribute("viewBox", `${x} ${y} ${size} ${size}`);
  }, undefined, easeInOut);
}

function closeUp(board, square, size = 520) {
  const { x, y } = board.center(square);
  const clamp = (value) => Math.min(Math.max(value - size / 2, 0), 800 - size);
  return [clamp(x), clamp(y), size];
}

/** The other pieces drop in around the two kings */
export async function setUp(match, fen, opening) {
  const { board, top, bottom } = match;
  board.show(fen);
  const pieces = [...board.pieces].filter(([name]) => !["e1", "e8"].includes(name))
    .sort(([a], [b]) => Math.abs(a.charCodeAt(0) - 101) - Math.abs(b.charCodeAt(0) - 101));
  const drop = ([name, node], t) => {
    const { x, y } = board.at(name);
    node.setAttribute("transform", `translate(${x} ${y - 50 * (1 - t)})`);
    node.setAttribute("opacity", t);
  };
  pieces.forEach((piece) => drop(piece, 0));
  await Promise.all([
    stagger(pieces, 220, 11, drop),
    tween(400, (t) => { top.style.opacity = t; bottom.style.opacity = t; }),
  ]);
  for (const [index, uci] of opening.moves.entries()) {
    await board.move(uci, opening.fens[index + 1], 100);
    await sleep(35);
  }
}

async function showOptions(match, ply, ms) {
  const rows = ply.options.slice(0, 4).map((option) => {
    const row = document.createElement("li");
    row.className = option.uci === ply.uci ? "chosen" : "";
    row.innerHTML = '<span></span><output></output><div class="track"><div class="fill"></div></div>';
    row.querySelector("span").textContent = option.san;
    return { p: option.p, share: row.querySelector("output"), fill: row.querySelector(".fill"), row };
  });
  match.options.replaceChildren(...rows.map(({ row }) => row));
  await tween(ms, (t) => rows.forEach(({ p, share, fill }) => {
    share.textContent = `${Math.round(p * t * 100)}%`;
    fill.style.transform = `scaleX(${p * t})`;
  }));
}

async function showOdds(match, share, ms) {
  const from = match.share;
  match.share = share;
  await tween(ms, (t) => { match.odds.textContent = `${Math.round(mix(from, share, t) * 100)}%`; });
}

async function say(match, line) {
  match.speech.textContent = "";
  await tween(line.length * 10, (t) => { match.speech.textContent = `“${line.slice(0, Math.ceil(line.length * t))}`; }, undefined, (t) => t);
  match.speech.textContent = `“${line}”`;
}

/** One move, told properly */
async function tell(match, ply, before, isKey) {
  const { board } = match;
  const target = ply.uci.slice(2, 4);
  const taken = PIECE_NAMES[readFen(before).get(target)?.toLowerCase()];
  if (ply.by === "jev") {
    await Promise.all([showOptions(match, ply, 280), board.think(ply.options, ply.uci, 430)]);
  }
  await board.move(ply.uci, ply.fen, 210);
  board.clearArrows();
  const after = [showOdds(match, ply.jevShare, 300)];
  if (ply.blunder && isKey) after.push(camera(match, closeUp(board, target), 420), board.stamp(target, "BLUNDER", 170));
  else if (taken && ply.by === "jev") {
    after.push(board.stamp(target, `TAKES THE ${taken}`, 170));
    board.layers.stamps.lastChild.classList.add("good");
  }
  if (ply.talk) after.push(say(match, ply.talk));
  await Promise.all(after);
  await sleep(ply.blunder && isKey ? 600 : ply.talk ? 480 : taken ? 360 : 130);
  if (match.view !== FULL && !(ply.blunder && isKey)) await camera(match, FULL, 320);
}

async function flash(match, ply, ms) {
  match.board.clearArrows();
  match.board.clearStamps();
  match.board.show(ply.fen, ply.uci);
  match.share = ply.jevShare;
  match.odds.textContent = `${Math.round(ply.jevShare * 100)}%`;
  await sleep(ms);
}

/** Which moves deserve time: all of them in a short game; the start, the worst blunders and the end in a long one */
function keyMoves(plies) {
  const worst = plies.map((ply, index) => ({ ply, index })).filter(({ ply }) => ply.blunder).sort((a, b) => b.ply.loss - a.ply.loss);
  const blunders = new Set(worst.slice(0, 2).map(({ index }) => index));
  const isTold = (index) => plies.length <= LONG_GAME || index < 2 || index >= plies.length - 3 || blunders.has(index);
  return { blunders, isTold };
}

export async function playMatch(match, game) {
  const { blunders, isTold } = keyMoves(game.plies);
  const quick = Math.max(34, QUICK_TOTAL_MS / game.plies.length);
  let before = game.start;
  for (const [index, ply] of game.plies.entries()) {
    await (isTold(index) ? tell(match, ply, before, blunders.has(index)) : flash(match, ply, quick));
    before = ply.fen;
  }
}

/** The losing king falls over, as players do with their own king to give up */
export async function finish(match, game, reasonText) {
  const { board, banner } = match;
  const last = game.plies.at(-1).fen;
  if (game.reason === "checkmate") {
    const loser = game.result === "1-0" ? "k" : "K";
    const square = [...readFen(last)].find(([, letter]) => letter === loser)[0];
    await camera(match, closeUp(board, square, 460), 420);
    const { x, y } = board.at(square);
    const node = board.pieces.get(square);
    board.layers.pieces.append(node);
    await tween(380, (t) => node.setAttribute("transform", `translate(${x} ${y}) rotate(${84 * t} 66 84)`), undefined, easeIn);
    await sleep(420);
  }
  const moves = Math.ceil((game.opening.length + game.plies.length) / 2);
  const isDrawn = game.result === "1/2-1/2";
  const jevWon = (game.result === "1-0") === (game.white === "jev");
  banner.querySelector("p").textContent = game.reason === "checkmate" ? "Checkmate." : "A draw.";
  banner.querySelector("span").textContent = isDrawn ? reasonText : `${jevWon ? "Jev" : game.opponentName} wins on move ${moves}`;
  await tween(240, (t) => { banner.style.opacity = t; banner.querySelector("p").style.transform = `scale(${1.25 - 0.25 * t})`; }, undefined, easeOut);
  await sleep(1150);
}
