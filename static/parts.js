// Pieces that several screens share.

import { nameOf } from "./catalog.js";
import { arrow, h, icon, spoken, svg } from "./dom.js";
import { chart, CHART_DOTS, daysLeft, euros, excerpt, show, showDay } from "./figures.js";

export const SOON_DAYS = 30;
const DUES = { insurance_due: "Seguro", inspection_due: "ITV" };
const DOT = 14;
const LONG = 9;
const LONGEST = 13;
const SHORT_WRITTEN = 3;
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
    const { length } = input.value;
    input.style.setProperty("--letters", Math.max(length, SHORT_WRITTEN));
    line.classList.toggle("long", length > LONG_WRITTEN);
    line.classList.toggle("longest", length > LONGEST_WRITTEN);
  };
  const input = h("input", { autocomplete: "off", input: fit, ...attributes });
  const line = h("span.line.written", {}, input, h("b", { "aria-hidden": "true" }, unit));
  fit();
  return line;
}

// Puts a name, and maybe a hint, over something to fill in.
export const ask = (name, hint, ...inside) => h("label.ask", {}, h("b", {}, name), hint && h("small", {}, hint), inside);

export function field(name, attributes, { hint, unit } = {}) {
  const input = h("input", { autocomplete: "off", ...attributes });
  return ask(name, hint, h("span.put", {}, input, unit && h("span", { "aria-hidden": "true" }, unit)));
}

// Says with words, and not only with a color, that something has to be done.
export const tag = (text, kind = "span.tag") => h(kind, {}, icon("warn"), text);

export function entry({ href, art, title, under, detail, notice, value, below }) {
  return h(
    "li",
    {},
    h(
      "a.entry",
      { href },
      icon(art.icon, art.color),
      h("span.what", {}, h("span", {}, title), h("small", {}, under), detail && h("small.detail", {}, detail), notice && h("small", {}, notice)),
      h("span.value", {}, h("b", {}, value), below && h("small", {}, below)),
      arrow(),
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

export const soonTag = (left) => left < SOON_DAYS && tag(left < 0 ? "Vencido" : "Vence pronto");

function dueEntry({ vehicle, name, day, left }) {
  return entry({
    href: `/vehiculos/${vehicle.code}`,
    art: vehicle,
    title: name,
    under: `${showDay(day)} · ${vehicle.name}`,
    value: inDays(left),
  });
}

export const dueList = (dues) => h("ul.list", {}, dues.map(dueEntry));

function column({ name, amount, dots }, isNow, sign) {
  const circles = Array.from({ length: CHART_DOTS }, (_, i) =>
    svg("circle", { cx: 5, cy: (CHART_DOTS - i) * DOT - DOT / 2, r: 5, class: i < dots && "on" }),
  );
  const drawing = svg("svg", { viewBox: `0 0 10 ${CHART_DOTS * DOT}`, "aria-hidden": "true" }, circles);
  return h(isNow ? "div.now" : "div", {}, h("small", {}, `${amount}${sign}`), drawing, h("small", {}, name));
}

// Columns of dots, one for each month. The kilometers leave out their sign, because it does not fit in small phones.
export function dotChart({ columns, dot }, unit = "€", sign = "\u00a0€") {
  return [
    h("div.chart", {}, columns.map((one, index) => column(one, index === columns.length - 1, sign))),
    h("small", {}, `Cada punto son unos ${dot}\u00a0${unit}.`),
  ];
}

export function chartCard(expenses) {
  const drawn = chart(expenses);
  return h("section.card", {}, h("h2", {}, `${euros(drawn.cents)} en seis meses`), dotChart(drawn));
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
    const box = h("span.box", {}, on.has(v.code) && svg("svg", { viewBox: "0 0 24 24" }, svg("path", { d: "m4 13 5 5L20 6" })));
    return h("a", attributes, icon(v.icon, v.color), h("span", {}, box, h("span", {}, v.name)));
  });
  return h("div.filter", { role: "group", "aria-label": "Vehículos que se ven" }, buttons);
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

// Opens a small window over the screen, with something to fill in or to choose.
export function openDialog(title, box, leaving) {
  const shut = h("button.tool", { type: "button", click: () => dialog.close() }, icon("close"), spoken(leaving));
  box.prepend(h("div.top", {}, h("h2", {}, title), shut));
  const dialog = h("dialog", { "aria-label": title, close: () => dialog.remove() }, box);
  // Inside the screen, so that it goes away with it.
  document.querySelector("main").append(dialog);
  dialog.showModal();
}

// A field that calls back with what is written in it.
export function searchBox(label, hint, value, search) {
  const input = ({ target }) => search(target.value);
  return field(label, { type: "search", value, input }, { hint });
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
