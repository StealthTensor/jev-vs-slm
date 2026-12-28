// The two-second opener: both kings arrive, then shrink onto their squares while the board forms around them.
import { easeInOut, easeOut, sleep, stagger, tween } from "../clock.js";
import { byId, mix, setKing, STAGE } from "./parts.js";

const ARRIVE_MS = 460;
const HOLD_MS = 900;
const GATHER_MS = 560;
const NS = "http://www.w3.org/2000/svg";

export function prepareVersus(game) {
  const root = byId("versus");
  const jevIsWhite = game.white === "jev";
  const sides = [["top", !jevIsWhite, game.opponentName], ["bottom", jevIsWhite, "Jev"]];
  const parts = sides.map(([place, isWhite, name]) => {
    const shade = isWhite ? "dark" : "light"; // the king has to stand out against its half
    root.querySelector(`.half.${place}`).classList.add(shade);
    const words = root.querySelector(`.duelist.${place}`);
    words.style.color = isWhite ? "var(--ink)" : "var(--night)";
    words.querySelector("h1").textContent = name;
    words.querySelector("p").textContent = `plays ${isWhite ? "White" : "Black"}`;
    const piece = root.querySelector(`.king.${place}`);
    setKing(piece, isWhite);
    return { place, isWhite, shade, words, piece, way: place === "top" ? -1 : 1 };
  });
  const tile = root.querySelector(".vs");
  parts.forEach(({ piece, words, way }) => arrive(piece, words, way, 0));
  tile.style.opacity = 0;
  return { root, parts, tile };
}

function arrive(piece, words, way, t) {
  piece.style.transform = `translateY(${way * (1 - t) * 270}px)`;
  words.style.transform = `translateX(${way * (1 - t) * 260}px)`;
  words.style.opacity = t;
}

/** Cover the board in the two halves' colours, so its squares can appear one by one */
function coverBoard(board, topShade) {
  const layer = document.createElementNS(NS, "g");
  const colors = { light: "var(--square-light)", dark: board.darkFill };
  const bottomShade = topShade === "light" ? "dark" : "light";
  const covers = Array.from({ length: 64 }, (_, index) => {
    const [column, row] = [index % 8, Math.floor(index / 8)];
    const cover = document.createElementNS(NS, "rect");
    const place = { x: column * 100 - 0.5, y: row * 100 - 0.5, width: 101, height: 101, fill: colors[row < 4 ? topShade : bottomShade] };
    Object.entries(place).forEach(([key, value]) => cover.setAttribute(key, value));
    layer.append(cover);
    return { cover, far: Math.hypot(column - 3.5, row - 3.5) };
  });
  board.layers.marks.before(layer);
  return { layer, ordered: covers.sort((a, b) => a.far - b.far).map(({ cover }) => cover) };
}

function gather({ root, parts, tile }, holder, board) {
  const box = holder.getBoundingClientRect();
  const square = box.width / 8;
  const field = root.querySelector(".field");
  const trips = parts.map(({ piece, isWhite }) => {
    const home = board.at(isWhite ? "e1" : "e8");
    const start = { x: piece.offsetLeft || parseFloat(getComputedStyle(piece).left), y: parseFloat(getComputedStyle(piece).top) };
    return { piece, dx: box.left + (home.x / 100) * square - start.x, dy: box.top + (home.y / 100) * square - start.y };
  });
  return (t) => {
    field.style.clipPath = `inset(${box.top * t}px ${(STAGE.width - box.right) * t}px ${(STAGE.height - box.bottom) * t}px ${box.left * t}px)`;
    trips.forEach(({ piece, dx, dy }) => {
      piece.style.transform = `translate(${dx * t}px, ${dy * t}px) scale(${mix(1, square / 560, t)})`;
    });
    const words = Math.max(0, 1 - t * 4);
    parts.forEach((part) => { part.words.style.opacity = words; });
    tile.style.opacity = words;
    tile.style.transform = `scale(${1 - 0.3 * t})`;
  };
}

export async function playVersus(scene, holder, board) {
  const { root, parts, tile } = scene;
  await Promise.all([
    stagger(parts, ARRIVE_MS, 90, ({ piece, words, way }, t) => arrive(piece, words, way, t)),
    sleep(ARRIVE_MS - 60).then(() => tween(200, (t) => { tile.style.opacity = t; tile.style.transform = `scale(${1.6 - 0.6 * t})`; })),
  ]);
  await sleep(HOLD_MS);
  const cover = coverBoard(board, parts[0].shade);
  await tween(GATHER_MS, gather(scene, holder, board), undefined, easeInOut);
  root.querySelector(".field").style.display = "none";
  return async () => {
    await stagger(cover.ordered, 180, 5, (node, t) => node.setAttribute("opacity", 1 - t), easeOut);
    cover.layer.remove();
  };
}
