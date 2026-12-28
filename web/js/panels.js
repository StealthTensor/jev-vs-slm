import { sleep, tween } from "./clock.js";

const SHOWN = 5;
const LETTER_MS = 18;

const element = (tag, className = "", text = "") => {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
};

export const seconds = (ms) => `${(ms / 1000).toFixed(1)} s`;

/** One player's side of the page */
export class Panel {
  constructor(root) {
    this.root = root;
    this.part = (name) => root.querySelector(`.${name}`);
    this.reset();
  }

  reset() {
    this.spent = 0;
    this.moves = 0;
    this.blunders = 0;
    this.fouls = 0;
    this.judged = false;
    this.root.classList.remove("moving");
    this.part("options")?.replaceChildren();
    if (this.part("speech")) this.part("speech").textContent = "";
    if (this.part("foul")) this.part("foul").textContent = "";
    this.#numbers();
  }

  introduce(name, about, hasNumbers = true) {
    this.part("name").textContent = name;
    this.part("about").textContent = about;
    this.part("numbers").hidden = !hasNumbers;
  }

  moving(isMoving) { this.root.classList.toggle("moving", isMoving); }

  record(ply) {
    this.moves += 1;
    this.spent += ply.ms;
    this.fouls += ply.illegal || ply.rambled ? 1 : 0;
    if (ply.loss !== undefined) {
      this.judged = true;
      this.blunders += ply.blunder ? 1 : 0;
    }
    this.#numbers();
  }

  #numbers() {
    const facts = [["per move", this.moves ? seconds(this.spent / this.moves) : "–"]];
    if (this.judged) facts.push(["blunders", this.blunders, this.blunders > 0]);
    if (this.part("speech")) facts.push(["bad answers", this.fouls, this.fouls > 0]);
    this.part("numbers").replaceChildren(...facts.map(([label, value, bad]) => {
      const box = element("div", bad ? "bad" : "");
      box.append(element("b", "", String(value)), element("span", "", label));
      return box;
    }));
  }

  /** Jev's five likeliest moves, with bars that grow to their percentage */
  async options(options, chosen, ms, signal) {
    const rows = options.slice(0, SHOWN).map((option) => {
      const row = element("li", option.uci === chosen ? "chosen" : "");
      const track = element("div", "track");
      const fill = element("div", "fill");
      const share = element("output");
      track.append(fill);
      row.append(element("span", "", option.san), track, share);
      return { row, fill, share, p: option.p };
    });
    this.part("options").replaceChildren(...rows.map(({ row }) => row));
    await tween(ms, (t) => rows.forEach(({ fill, share, p }) => {
      fill.style.transform = `scaleX(${p * t})`;
      share.textContent = `${Math.round(p * t * 100)}%`;
    }), signal);
  }

  /** What went wrong before the small model gave a legal move, if anything */
  foul({ illegal, rambled }) {
    this.part("foul").textContent = illegal ? `Illegal move: ${illegal}` : rambled ? `Not a move: “${rambled}”` : "";
  }

  async say(line, signal, letterMs = LETTER_MS) {
    const speech = this.part("speech");
    for (let end = 1; end <= line.length; end++) {
      speech.textContent = line.slice(0, end);
      await sleep(letterMs, signal);
    }
  }
}

/** The strip under the board: who the referee thinks is winning */
export class Balance {
  constructor(root) {
    this.root = root;
    this.fill = root.querySelector("i");
    this.share = 0.5;
  }

  start(opponent) {
    this.root.hidden = false;
    this.root.querySelector("#balance-name").textContent = opponent;
    this.share = 0.5;
    this.fill.style.transform = "scaleX(0.5)";
  }

  hide() { this.root.hidden = true; }

  async set(share, ms, signal) {
    const from = this.share;
    this.share = share;
    await tween(ms, (t) => { this.fill.style.transform = `scaleX(${from + (share - from) * t})`; }, signal);
  }
}
