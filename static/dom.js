// Pieces of the screens. The texts are never read as HTML, so what people write cannot break the page.

import { catalog } from "./catalog.js";

const SVG = "http://www.w3.org/2000/svg";

function fill(element, attributes, children) {
  for (const [name, value] of Object.entries(attributes)) {
    if (typeof value === "function") {
      element.addEventListener(name, value);
    } else if (value !== false && value !== null && value !== undefined) {
      element.setAttribute(name, value === true ? "" : value);
    }
  }
  element.append(...children.flat(Infinity).filter((child) => child || child === 0));
  return element;
}

// Creates an element. "a.button" has a class, a function listens to an event, and the empty children are left out.
export function h(kind, attributes = {}, ...children) {
  const [tag, ...classes] = kind.split(".");
  const element = document.createElement(tag);
  return fill(element, { class: classes.join(" ") || null, ...attributes }, children);
}

export function svg(tag, attributes = {}, ...children) {
  return fill(document.createElementNS(SVG, tag), attributes, children);
}

// Whoever uses an icon has to say in words what it means.
export function icon(name, color = "rojo") {
  const drawing = svg("svg", { class: "icon", "aria-hidden": "true" }, svg("use", { href: `#${name}` }));
  drawing.style.setProperty("--tint", catalog.colors[color][1]);
  return drawing;
}

// Shows that something opens another screen.
export function arrow() {
  const drawing = icon("go");
  drawing.classList.add("go");
  return drawing;
}

export const spoken = (text) => h("span.spoken", {}, text);
