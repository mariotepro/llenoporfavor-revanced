// Pieces that several screens share.

import { nameOf } from "./catalog.js";
import { h, icon, spoken, svg } from "./dom.js";
import { CHART_DOTS, daysLeft, euros, excerpt, show, showDay } from "./figures.js";

export const SOON_DAYS = 30;
const DUES = { insurance_due: "Seguro", inspection_due: "ITV" };
const DOT = 14;
const LONG = 9;
const LONGEST = 13;
const LONG_WRITTEN = 6;
const LONGEST_WRITTEN = 8;

export const link = (href, text) => h("a.button.secondary", { href }, text);

// Writes an amount as big as it fits in one line.
export function big(text) {
  const size = [text.length > LONG && "long", text.length > LONGEST && "longest"].filter(Boolean);
  return h(["strong", "big", ...size].join("."), {}, text);
}

// Field for the number that matters most. It is as wide as what is written, so that its unit stays next to it.
export function bigInput(attributes, unit) {
  const fit = () => {
    const { length } = input.value || input.placeholder;
    input.style.setProperty("--letters", length);
    line.classList.toggle("long", length > LONG_WRITTEN);
    line.classList.toggle("longest", length > LONGEST_WRITTEN);
  };
  const input = h("input", { autocomplete: "off", input: fit, ...attributes });
  const line = h("span.line.written", {}, input, h("b", { "aria-hidden": "true" }, unit));
  fit();
  return line;
}

export const row = (name, attributes, hint) =>
  h("label", {}, h("span", {}, name, hint && h("small", {}, hint)), h("input", { autocomplete: "off", ...attributes }));

function entry({ href, art, title, under, detail, notice, value, below, isUrgent }) {
  return h(
    "li",
    {},
    h(
      "a.entry",
      { href },
      icon(art.icon, art.color),
      h("span.what", {}, h("span", {}, title), h("small", {}, under), detail && h("small.detail", {}, detail), notice && h("small", {}, notice)),
      h(isUrgent ? "span.value.urgent" : "span.value", {}, h("b", {}, value), below && h("small", {}, below)),
    ),
  );
}

export const titleOf = (expense) => expense.work || nameOf(expense.kind);

// While searching, each expense also shows the lines of its note that have been found.
export function expenseList(expenses, vehicles, wanted = "") {
  const owners = new Map(vehicles.map((v) => [v.code, v]));
  const rows = expenses.map((e) =>
    entry({
      href: `/gastos/${e.code}`,
      art: owners.get(e.vehicle),
      title: titleOf(e),
      under: `${showDay(e.day)} · ${owners.get(e.vehicle).name}`,
      detail: excerpt(e.note, wanted),
      notice: e.is_before && "Antes de tu compra: no suma",
      value: e.cents ? euros(e.cents) : "Sin coste",
      below: e.km && `${show(e.km)} km`,
    }),
  );
  return h("ul.list", {}, rows);
}

const inDays = (count) => `${count} ${count === 1 ? "día" : "días"}`;

export function when(left) {
  if (left < 0) {
    return `venció hace ${inDays(-left)}`;
  }
  if (left === 0) {
    return "vence hoy";
  }
  return left === 1 ? "falta 1 día" : `faltan ${inDays(left)}`;
}

// Returns what has to be renewed, the most urgent first.
export function duesOf(vehicles) {
  const all = vehicles.flatMap((vehicle) =>
    Object.entries(DUES).map(([field, name]) => ({ vehicle, name, day: vehicle[field] })),
  );
  const found = all.filter(({ day }) => day).map((due) => ({ ...due, left: daysLeft(due.day) }));
  return found.sort((a, b) => a.left - b.left);
}

function shortly(left) {
  if (left < 0) {
    return "Vencido";
  }
  return left === 0 ? "Hoy" : inDays(left);
}

function dueEntry({ vehicle, name, day, left }) {
  const soon = left < SOON_DAYS ? "falta poco" : "faltan";
  return entry({
    href: `/vehiculos/${vehicle.code}`,
    art: vehicle,
    title: name,
    under: `${showDay(day)} · ${vehicle.name}`,
    value: shortly(left),
    below: left > 0 && soon,
    isUrgent: left < SOON_DAYS,
  });
}

export const dueList = (dues) => h("ul.list", {}, dues.map(dueEntry));

function column({ name, euros: amount, dots }, isNow) {
  const circles = Array.from({ length: CHART_DOTS }, (_, i) =>
    svg("circle", { cx: 5, cy: (CHART_DOTS - i) * DOT - DOT / 2, r: 5, class: i < dots && "on" }),
  );
  const drawing = svg("svg", { viewBox: `0 0 10 ${CHART_DOTS * DOT}`, "aria-hidden": "true" }, circles);
  return h(isNow ? "div.now" : "div", {}, h("small", {}, amount), drawing, h("small", {}, name));
}

export function dotChart({ columns, dot }) {
  return [
    h("div.chart", {}, columns.map((one, index) => column(one, index === columns.length - 1))),
    h("small", {}, `Euros al mes. Cada punto son unos ${dot}\u00a0€.`),
  ];
}

// Switches the vehicles on and off. Without any there would be nothing to see, so it means all of them.
export function vehicleFilter(vehicles, on, address) {
  if (vehicles.length < 2) {
    return null;
  }
  const after = (code) => {
    const next = vehicles.map((v) => v.code).filter((other) => on.has(other) !== (other === code));
    return address(next.length === vehicles.length ? [] : next);
  };
  const buttons = vehicles.map((v) => {
    const attributes = { href: after(v.code), role: "switch", "aria-checked": `${on.has(v.code)}`, "data-replace": true };
    return h("a", attributes, icon(v.icon, v.color), spoken(v.name));
  });
  const names = vehicles.filter((v) => on.has(v.code)).map((v) => v.name);
  const isAll = names.length === vehicles.length;
  return [h("div.filter", {}, buttons), !isAll && h("p.note", {}, `Solo ${names.join(", ")}`)];
}

export function bars(sums, name) {
  return sums.map(([key, cents]) =>
    h(
      "div.bar",
      {},
      h("p.ends", {}, h("span", {}, name(key)), h("b", {}, euros(cents))),
      h("progress", { value: cents, max: Math.max(sums[0][1], 1), "aria-hidden": "true" }),
    ),
  );
}

export function deletion(title, warning, onConfirm) {
  return h(
    "details",
    {},
    h("summary.button.danger", {}, title),
    h("p", {}, `${warning} No se puede deshacer.`),
    h("button.danger", { type: "button", click: onConfirm }, "Sí, borrar"),
  );
}

// A field that calls back with what is written in it.
export function searchBox(label, hint, value, search) {
  const input = ({ target }) => search(target.value);
  return h("input", { type: "search", value, placeholder: hint, "aria-label": label, input });
}

const PLATE = /^(\d{4})[\s-]*([B-DF-HJ-NP-TV-Z]{3})$/;
const STARS = 12;

function stars() {
  const turn = (i) => (i * 2 * Math.PI) / STARS;
  const dots = Array.from({ length: STARS }, (_, i) =>
    svg("circle", { cx: 10 + 7.5 * Math.sin(turn(i)), cy: 10 - 7.5 * Math.cos(turn(i)), r: 1.3 }),
  );
  return svg("svg", { viewBox: "0 0 20 20" }, dots);
}

const band = () => h("span.band", { "aria-hidden": "true" }, stars(), "E");

// Draws a number plate. Only the Spanish ones since 2000 have a known shape, so the others go without the blue band.
export function plate(text) {
  const [, digits, letters] = PLATE.exec(text) ?? [];
  return h("span.plate", {}, digits && band(), h("span.number", {}, digits ? `${digits} ${letters}` : text));
}

export function plateInput(attributes) {
  const blue = band();
  const check = () => {
    const text = input.value.trim().toUpperCase();
    blue.hidden = Boolean(text) && !PLATE.test(text);
  };
  const hints = { placeholder: "0000 BBB", autocapitalize: "characters", autocomplete: "off" };
  const input = h("input", { ...hints, input: check, ...attributes });
  check();
  return h("span.plate", {}, blue, input);
}

export const vehicleLine = (vehicle) =>
  h("div.vehicle.small", {}, icon(vehicle.icon, vehicle.color), h("b", {}, vehicle.name));
