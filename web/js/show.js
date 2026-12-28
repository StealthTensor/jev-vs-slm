import { sleep } from "./clock.js";

export const NORMAL = { think: 700, slide: 260, stamp: 180, hold: 350, balance: 300, letter: 18 };

/** Play one finished move on the page. `fen` is the position after it. */
export async function showPly(view, ply, fen, pace, signal) {
  const { board, left, right, balance } = view;
  const panel = ply.by === "jev" ? left : right;
  left.moving(panel === left);
  right.moving(panel === right);
  if (ply.by === "jev" && ply.options.length) {
    await Promise.all([
      left.options(ply.options, ply.uci, pace.think * 0.65, signal),
      board.think(ply.options, ply.uci, pace.think, signal),
    ]);
  }
  if (panel === right) right.foul(ply);
  await board.move(ply.uci, fen, pace.slide, signal);
  board.clearArrows();
  panel.record(ply);
  const after = [];
  if (ply.jevShare !== undefined) after.push(balance.set(ply.jevShare, pace.balance, signal));
  if (ply.blunder) after.push(board.stamp(ply.uci.slice(2, 4), "BLUNDER", pace.stamp, signal));
  if (ply.talk) after.push(right.say(ply.talk, signal, pace.letter));
  await Promise.all(after);
  await sleep(ply.blunder ? pace.hold * 2 : pace.hold, signal);
}

export const REASONS = {
  checkmate: "by checkmate", stalemate: "stalemate", "insufficient material": "not enough pieces left",
  "threefold repetition": "same position three times", "fifty moves": "fifty moves without progress",
};

export function announce(result, reason, jevIsWhite, opponent) {
  const how = REASONS[reason] ?? reason;
  if (result === "1/2-1/2") return `Draw: ${how}.`;
  const jevWon = (result === "1-0") === jevIsWhite;
  return `${jevWon ? "Jev" : opponent} won, ${how}.`;
}
