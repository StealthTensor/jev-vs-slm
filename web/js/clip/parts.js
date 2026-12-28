// Small things every scene of the clip needs.
export const byId = (id) => document.getElementById(id);
export const mix = (from, to, t) => from + (to - from) * t;
export const STAGE = { width: 1080, height: 1350 };

export const element = (tag, className = "", text = "") => {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
};

export function king(isWhite) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("width", 100);
  use.setAttribute("height", 100);
  svg.append(use);
  setKing(svg, isWhite);
  return svg;
}

export const setKing = (svg, isWhite) => svg.querySelector("use").setAttribute("href", `pieces.svg#${isWhite ? "w" : "b"}k`);

/** "Qwen3.5 4B" -> "Qwen" */
export const shortName = (name) => name.match(/^[A-Za-z]+/)?.[0] ?? name;

/** Rise into place */
export const rise = (node, t, distance = 40) => {
  node.style.opacity = t;
  node.style.transform = `translateY(${(1 - t) * distance}px)`;
};
