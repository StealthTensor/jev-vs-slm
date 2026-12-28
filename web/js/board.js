import { tween } from "./clock.js";

const NS = "http://www.w3.org/2000/svg";
const SIZE = 100;
const FILES = "abcdefgh";
let boards = 0;

const make = (tag, attributes = {}, parent = null) => {
  const node = document.createElementNS(NS, tag);
  Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
  parent?.append(node);
  return node;
};

const pieceId = (letter) => (letter === letter.toUpperCase() ? "w" : "b") + letter.toLowerCase();

/** "rnbq.../8/..." -> Map of square name to piece letter */
export function readFen(fen) {
  const pieces = new Map();
  fen.split(" ")[0].split("/").forEach((row, index) => {
    let file = 0;
    for (const mark of row) {
      if (/\d/.test(mark)) file += Number(mark);
      else pieces.set(FILES[file++] + (8 - index), mark);
    }
  });
  return pieces;
}

function arrowPath(from, to, width) {
  const length = Math.hypot(to.x - from.x, to.y - from.y);
  const angle = (Math.atan2(to.y - from.y, to.x - from.x) * 180) / Math.PI;
  const head = Math.max(24, width * 2.1);
  const end = length - 12;
  const half = width / 2;
  return {
    d: `M18 ${-half}L${end - head} ${-half}L${end - head} ${-head * 0.62}L${end} 0L${end - head} ${head * 0.62}L${end - head} ${half}L18 ${half}Z`,
    transform: `translate(${from.x} ${from.y}) rotate(${angle})`,
  };
}

export class Board {
  constructor(holder, onSquare) {
    this.holder = holder;
    this.flipped = false;
    this.fen = "";
    this.darkFill = `url(#dots-${boards})`; // its own pattern, because a hidden board would hide a shared one
    this.svg = make("svg", { viewBox: "0 0 800 800", role: "img", "aria-label": "Chess board" });
    this.layers = {};
    this.#drawSquares(onSquare);
    ["marks", "pieces", "arrows", "stamps"].forEach((name) => { this.layers[name] = make("g", {}, this.svg); });
    holder.replaceChildren(this.svg);
  }

  #drawSquares(onSquare) {
    const defs = make("defs", {}, this.svg);
    const dots = make("pattern", { id: `dots-${boards++}`, width: 10, height: 10, patternUnits: "userSpaceOnUse" }, defs);
    make("rect", { width: 10, height: 10, fill: "var(--square-dark)" }, dots);
    make("circle", { cx: 5, cy: 5, r: 1.7, fill: "var(--square-dot)" }, dots);
    this.squares = [];
    for (let index = 0; index < 64; index++) {
      const column = index % 8;
      const row = Math.floor(index / 8);
      const square = make("rect", {
        class: "square", x: column * SIZE, y: row * SIZE, width: SIZE, height: SIZE,
        fill: (column + row) % 2 ? this.darkFill : "var(--square-light)",
      }, this.svg);
      square.addEventListener("click", () => onSquare?.(this.#name(column, row)));
      this.squares.push(square);
    }
    this.coords = make("g", { class: "coords" }, this.svg);
    this.#drawCoords();
  }

  #drawCoords() {
    this.coords.replaceChildren();
    for (let i = 0; i < 8; i++) {
      make("text", { x: 5, y: i * SIZE + 18 }, this.coords).textContent = this.#name(0, i)[1];
      make("text", { x: i * SIZE + 87, y: 794 }, this.coords).textContent = this.#name(i, 7)[0];
    }
  }

  #name(column, row) {
    return this.flipped ? FILES[7 - column] + (row + 1) : FILES[column] + (8 - row);
  }

  /** Top-left corner of a square */
  at(name) {
    const file = FILES.indexOf(name[0]);
    const rank = Number(name[1]);
    return this.flipped ? { x: (7 - file) * SIZE, y: (rank - 1) * SIZE } : { x: file * SIZE, y: (8 - rank) * SIZE };
  }

  center(name) {
    const { x, y } = this.at(name);
    return { x: x + SIZE / 2, y: y + SIZE / 2 };
  }

  flip(flipped) {
    this.flipped = flipped;
    this.#drawCoords();
    if (this.fen) this.show(this.fen);
  }

  /** Draw a position with no animation */
  show(fen, lastMove = null) {
    this.fen = fen;
    this.pieces = new Map();
    this.layers.pieces.replaceChildren();
    readFen(fen).forEach((letter, name) => {
      const piece = make("use", { class: "piece", href: `pieces.svg#${pieceId(letter)}`, width: SIZE, height: SIZE }, this.layers.pieces);
      const { x, y } = this.at(name);
      piece.setAttribute("transform", `translate(${x} ${y})`);
      this.pieces.set(name, piece);
    });
    this.mark(lastMove ? [lastMove.slice(0, 2), lastMove.slice(2, 4)] : [], "last");
  }

  mark(names, style) {
    this.layers.marks.replaceChildren();
    names.forEach((name) => {
      const { x, y } = this.at(name);
      make("rect", { class: style, x, y, width: SIZE, height: SIZE }, this.layers.marks);
    });
  }

  addTargets(names) {
    names.forEach((name) => {
      const { x, y } = this.center(name);
      make("circle", { class: "target", cx: x, cy: y, r: 14 }, this.layers.marks);
    });
  }

  /** Slide a piece, then settle on the real position after the move */
  async move(uci, fenAfter, ms, signal) {
    const [from, to] = [uci.slice(0, 2), uci.slice(2, 4)];
    const piece = this.pieces?.get(from);
    this.clearStamps();
    if (piece) {
      const [a, b] = [this.at(from), this.at(to)];
      this.layers.pieces.append(piece);
      await tween(ms, (t) => piece.setAttribute("transform", `translate(${a.x + (b.x - a.x) * t} ${a.y + (b.y - a.y) * t})`), signal);
    }
    this.show(fenAfter, uci);
  }

  /** Jev's options as arrows: the wider the arrow, the higher the percentage */
  async think(options, chosen, ms, signal) {
    this.clearArrows();
    const arrows = [...options].reverse().map((option) => {
      const width = 8 + 34 * Math.sqrt(option.p);
      const shape = arrowPath(this.center(option.uci.slice(0, 2)), this.center(option.uci.slice(2, 4)), width);
      return { node: make("path", { class: "arrow", ...shape, opacity: 0 }, this.layers.arrows), option };
    });
    const strength = (p) => 0.25 + 0.6 * Math.sqrt(p);
    await tween(ms * 0.65, (t) => arrows.forEach(({ node, option }) => node.setAttribute("opacity", strength(option.p) * t)), signal);
    await tween(ms * 0.35, (t) => arrows.forEach(({ node, option }) => {
      const full = strength(option.p);
      node.setAttribute("opacity", option.uci === chosen ? full + (0.95 - full) * t : full * (1 - t));
    }), signal);
  }

  clearArrows() { this.layers.arrows.replaceChildren(); }
  clearStamps() { this.layers.stamps.replaceChildren(); }

  /** Slam a word onto a square */
  async stamp(name, word, ms, signal) {
    const { x, y } = this.center(name);
    const width = 40 + word.length * 21;
    const left = Math.min(Math.max(x, width / 2 + 6), 794 - width / 2);
    const top = Math.max(y - 58, 30);
    const group = make("g", { class: "stamp" }, this.layers.stamps);
    make("rect", { x: -width / 2, y: -26, width, height: 52 }, group);
    make("text", { x: 0, y: 1 }, group).textContent = word;
    await tween(ms, (t) => {
      group.setAttribute("transform", `translate(${left} ${top}) scale(${1.5 - 0.5 * t})`);
      group.setAttribute("opacity", t);
    }, signal);
  }
}
