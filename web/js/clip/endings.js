// After the game: every result, the reason for the mistakes, and what one more line changed.
import { Board } from "../board.js";
import { easeInOut, sleep, stagger, tween } from "../clock.js";
import { byId, element, king, mix, rise, shortName } from "./parts.js";

const PER_SIDE = 3;
const THIN = 0.12; // arrow weight that still fits a one-square move

function resultTile(game) {
  const kind = !game ? "waiting" : game.jevScore === 1 ? "won" : game.jevScore === 0 ? "lost-game" : "drew";
  const tile = element("div", `tile ${kind}`);
  if (game) tile.append(king(game.white === "jev"));
  tile.dataset.game = game?.id ?? "";
  return tile;
}

export function prepareScore(games, shown) {
  const root = byId("score");
  const table = root.querySelector(".table");
  const played = games.filter((game) => game.style === shown.style);
  const models = [...new Set([shown.opponentName, ...played.map((game) => game.opponentName)])];
  const [asWhite, asBlack] = ["Jev as White", "Jev as Black"].map((text) => element("p", "side-label", text));
  asWhite.style.gridArea = "1 / 2 / 2 / 5";
  asBlack.style.gridArea = "1 / 6 / 2 / 9";
  table.append(asWhite, asBlack);
  models.forEach((name, index) => {
    const mine = (isWhite) => played.filter((game) => game.opponentName === name && (game.white === "jev") === isWhite);
    const tiles = [true, false].flatMap((isWhite) => Array.from({ length: PER_SIDE }, (_, place) => resultTile(mine(isWhite)[place])));
    [element("p", "model", name), ...tiles].forEach((node, column) => {
      node.style.gridRow = index + 2;
      node.style.gridColumn = column + 1 + (column > PER_SIDE ? 1 : 0); // a gap between Jev's White and Black games
      table.append(node);
    });
  });
  const count = (score) => played.filter((game) => game.jevScore === score).length;
  const repeats = played.filter((game) => game.reason === "threefold repetition").length;
  root.querySelector(".totals").replaceChildren(...[["won", 1], ["drawn", 0.5], ["lost", 0]].map(([word, score]) => {
    const box = element("div", `${word}-count`);
    box.append(element("b", "", String(count(score))), element("span", "", word));
    return box;
  }));
  root.querySelector(".big").textContent = `That was one of ${played.length} games.`;
  root.querySelector(".small").textContent = `In ${repeats} of the draws, both sides repeated the same moves until the rules ended the game.`;
  return root;
}

/** The board shrinks into its own square of the results table */
export async function playScore(root, match, shownId) {
  const target = root.querySelector(`[data-game="${shownId}"]`).getBoundingClientRect();
  const holder = match.root.querySelector(".holder");
  const box = holder.getBoundingClientRect();
  const others = [...root.querySelectorAll(".tile")].filter((tile) => tile.dataset.game !== shownId);
  const later = [...root.querySelectorAll(".totals > div"), root.querySelector(".small")];
  [...others, ...later].forEach((node) => { node.style.opacity = 0; });
  root.classList.add("on");
  const words = [root.querySelector(".big"), ...root.querySelectorAll(".side-label, .model")];
  await tween(560, (t) => {
    holder.style.transform = `translate(${(target.left - box.left) * t}px, ${(target.top - box.top) * t}px) scale(${mix(1, target.width / box.width, t)})`;
    const gone = Math.max(0, 1 - t * 3);
    [match.top, match.bottom].forEach((panel) => { panel.style.opacity = gone; });
    words.forEach((node) => rise(node, Math.max(0, t * 2 - 1), 30));
  }, undefined, easeInOut);
  await tween(120, (t) => { holder.style.opacity = 1 - t; });
  match.root.classList.remove("on");
  await stagger(others, 160, 26, (tile, t) => { tile.style.opacity = t; tile.style.transform = `scale(${0.9 + 0.1 * t})`; });
  await stagger(later, 260, 110, (node, t) => rise(node, t, 30));
  await sleep(1700);
}

const type = (node, text, ms) => tween(ms, (t) => { node.textContent = `“${text.slice(0, Math.ceil(text.length * t))}`; }, undefined, (t) => t)
  .then(() => { node.textContent = `“${text}”`; });

export function prepareWhy(game) {
  const root = byId("why");
  const { lesson } = game;
  const board = new Board(root.querySelector(".board"));
  board.flip(game.white !== "jev");
  board.show(lesson.fen);
  const isLow = board.center(lesson.uci.slice(2, 4)).y > 400;
  board.svg.setAttribute("viewBox", `0 ${isLow ? 400 : 0} 800 400`);
  const name = shortName(game.opponentName);
  root.querySelector(".big").textContent = `Why did ${name} throw away its ${lesson.piece}?`;
  const [first, second] = root.querySelectorAll(".label");
  first.textContent = `All ${name} was told about that move:`;
  second.textContent = "So a small script added one more line:";
  root.querySelector(".outcome").textContent = `Asked again, ${name} moves its ${lesson.insteadPiece} instead.`;
  return { root, board, lesson };
}

export async function playWhy({ root, board, lesson }, previous) {
  const [first, second] = root.querySelectorAll(".label");
  const [told, added] = root.querySelectorAll(".told");
  const outcome = root.querySelector(".outcome");
  [first, second, outcome].forEach((node) => { node.style.opacity = 0; });
  root.classList.add("on");
  previous.classList.remove("on");
  await stagger([root.querySelector(".big"), root.querySelector(".board")], 320, 90, (node, t) => rise(node, t));
  const wrong = board.think([{ uci: lesson.uci, p: THIN }], lesson.uci, 380);
  board.layers.arrows.lastChild.classList.add("bad");
  await wrong;
  await tween(200, (t) => rise(first, t, 20));
  await type(told, lesson.told, 420);
  await sleep(750);
  await tween(200, (t) => rise(second, t, 20));
  await type(added, lesson.added, 750);
  await sleep(700);
  await board.think([{ uci: lesson.insteadUci, p: THIN }], lesson.insteadUci, 380);
  await tween(240, (t) => rise(outcome, t, 20));
  await sleep(1400);
}

export function prepareChange(quality, game, isDraft) {
  const root = byId("change");
  const find = (key, style) => {
    const row = quality.find((item) => item.player === `${key}-${style}`);
    return row && (row.complete || isDraft) ? row : null;
  };
  const jevKey = find(game.jevKey, "facts") && find(game.jevKey, "described") ? game.jevKey : isDraft ? "jev" : null;
  if (!jevKey) throw new Error("this Jev version has no finished scores yet; add &draft=1 to use Jev 1.13's");
  const drops = [["Jev", jevKey], [game.opponentName, game.opponent]].map(([name, key]) => {
    const [before, after] = [find(key, "described"), find(key, "facts")].map((row) => row.blunders);
    const node = element("div", "drop");
    node.innerHTML = '<div class="head"><h3></h3><p><span class="was"></span><b></b></p></div><div class="gauge"><i class="ghost"></i><i class="now"></i></div>';
    node.querySelector("h3").textContent = name;
    node.querySelector(".ghost").style.transform = `scaleX(${before / 100})`;
    return { node, before, after, number: node.querySelector("b"), was: node.querySelector(".was"), fill: node.querySelector(".now") };
  });
  root.querySelector(".drops").replaceChildren(...drops.map(({ node }) => node));
  root.querySelector(".big").textContent = "Same models.\nOne more line per move.";
  root.querySelector(".label").textContent = "Big mistakes per 100 moves, before and after";
  const version = jevKey === game.jevKey ? "" : " Jev 1.13.";
  root.querySelector(".small").textContent = `Same ${find(jevKey, "described").positions} positions, judged by Stockfish.${version}\nPart 1 of 2. Next: I try to train a model that beats it.`;
  return { root, drops };
}

export async function playChange({ root, drops }, previous) {
  const draw = (t) => drops.forEach(({ number, fill, before, after }) => {
    const value = mix(before, after, t);
    number.textContent = Math.round(value);
    fill.style.transform = `scaleX(${value / 100})`;
  });
  draw(0);
  drops.forEach(({ was, before }) => { was.textContent = Math.round(before); was.style.opacity = 0; });
  root.classList.add("on");
  previous.classList.remove("on");
  await stagger([root.querySelector(".big"), root.querySelector(".label"), ...drops.map(({ node }) => node), root.querySelector(".small")], 300, 80, (node, t) => rise(node, t));
  await sleep(700);
  await Promise.all([tween(1000, draw, undefined, easeInOut), tween(400, (t) => drops.forEach(({ was }) => { was.style.opacity = t; }))]);
  await sleep(2500);
}
