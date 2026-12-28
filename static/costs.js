// What a vehicle uses and what each kilometer costs: how it is worked out and its screen.

import { KIND_GROUPS } from "./catalog.js";
import { h, svg } from "./dom.js";
import {
  consumption,
  daysLeft,
  euros,
  kilometersChart,
  paid,
  per100Km,
  priceOf,
  refuelings,
  show,
  showDay,
  today,
  total,
  YEAR_DAYS,
} from "./figures.js";
import { bars, big, dotChart, link, tag, vehicleLine } from "./parts.js";

const GROUPS = { Combustible: ["repostaje"], ...KIND_GROUPS };
// With less than this, what is paid once a year still weighs too much.
const ALMOST_A_YEAR = 330;
// How far from the usual a refueling has to be to stand out, and how many are needed to know what is usual.
const ODD_PERCENT = 15;
const ENOUGH = 4;
const SHOWN_FILLS = 6;
// More points would be too close to each other in a phone.
const MAX_POINTS = 12;
const WITHOUT_TANK = new Set(["Eléctrico", "Ninguno"]);
const NO_BREAK_SPACE = "\u00a0";
export const NO_REFUELINGS = "Para saber cuánto gastas, apunta dos depósitos llenos con sus kilómetros.";

/* Working it out */

const lastYear = (expenses, now = today()) => paid(expenses).filter((e) => daysLeft(e.day, now) > -YEAR_DAYS);

// Returns how many liters it uses each 100 kilometers, or nothing if it is not known.
export const usedIn = (expenses, now) => per100Km(consumption(lastYear(expenses, now)));

// Returns what was paid between the first and the last known kilometers of the last year, except buying the vehicle.
// Without two of them there is nothing to divide by.
export function realCost(expenses, now = today()) {
  const mine = lastYear(expenses, now).filter((e) => e.kind !== "compra");
  const read = mine.filter((e) => e.km).sort((a, b) => a.km - b.km);
  const [first, last] = [read[0], read.at(-1)];
  if (!first || first.km === last.km) {
    return null;
  }
  const km = last.km - first.km;
  // What was paid the first day is for the kilometers that came before.
  const counted = mine.filter((e) => e.day > first.day && e.day <= last.day);
  if (!counted.length) {
    return null;
  }
  const groups = Object.entries(GROUPS).map(([name, kinds]) => [
    name,
    Math.round((total(counted.filter((e) => kinds.includes(e.kind))) * 100) / km),
  ]);
  return {
    km,
    since: first.day,
    days: daysLeft(last.day, first.day),
    cents: total(counted),
    // Of 100 kilometers. Adding up what is shown gives the total that is shown.
    groups: groups.filter(([, cents]) => cents).sort((a, b) => b[1] - a[1]),
    each: groups.reduce((sum, [, cents]) => sum + cents, 0),
    hundredths: counted.reduce((sum, e) => sum + (e.hundredths ?? 0), 0),
  };
}

export const perKm = ({ each }) => euros(Math.round(each / 100));

function middle(numbers) {
  const sorted = numbers.toSorted((a, b) => a - b);
  const half = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[half] : (sorted[half - 1] + sorted[half]) / 2;
}

const rateOf = ([used, km]) => used / km;

// Returns, for each refueling, how many per cent it is above or below the usual, or nothing if it is normal.
export function oddities(fills) {
  const rates = fills.filter(({ trip }) => trip).map(({ trip }) => rateOf(trip));
  const usual = rates.length >= ENOUGH ? middle(rates) : null;
  return fills.map(({ trip }) => {
    const percent = usual && trip ? Math.round((rateOf(trip) / usual - 1) * 100) : 0;
    return Math.abs(percent) > ODD_PERCENT ? percent : 0;
  });
}

const hasTank = ({ fuel }) => !WITHOUT_TANK.has(fuel);

/* Its card in the vehicle and in the figures */

const eachHundred = (liters) => `${liters}${NO_BREAK_SPACE}L cada 100${NO_BREAK_SPACE}km`;

export function costCard(vehicle, expenses) {
  const cost = realCost(expenses);
  const used = usedIn(expenses);
  if (!cost && !used) {
    return hasTank(vehicle) && h("section.card", {}, h("h2", {}, "Consumo y costes"), h("p", {}, NO_REFUELINGS));
  }
  return h(
    "section.card",
    {},
    h("h2", {}, "Consumo y costes"),
    cost && [big(perKm(cost)), h("p", {}, "por cada kilómetro")],
    used && h("p", {}, "Gasta ", h("b", {}, eachHundred(used))),
    link(`/vehiculos/${vehicle.code}/costes`, "Ver consumo y costes"),
  );
}

/* Charts */

const WIDTH = 320;
const HEIGHT = 150;
const EDGE = 12;
// Small changes have to look small.
const MARGIN = 0.15;

function drawing(values, chosen) {
  const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
  const low = Math.min(...values, mean * (1 - MARGIN));
  const high = Math.max(...values, mean * (1 + MARGIN));
  const x = (index) => EDGE + (index * (WIDTH - 2 * EDGE)) / (values.length - 1);
  const y = (value) => HEIGHT - EDGE - ((value - low) * (HEIGHT - 2 * EDGE)) / (high - low);
  const points = values.map((value, index) => `${x(index)},${y(value)}`).join(" ");
  const circles = values.map((value, index) =>
    svg("circle", { cx: x(index), cy: y(value), r: index === chosen ? 7 : 5, class: index === chosen && "now" }),
  );
  return svg(
    "svg",
    { viewBox: `0 0 ${WIDTH} ${HEIGHT}`, "aria-hidden": "true" },
    svg("line", { x1: 0, x2: WIDTH, y1: y(mean), y2: y(mean) }),
    svg("polyline", { points }),
    circles,
  );
}

// A line with a point for each refueling. Touching it anywhere tells the number of the nearest one.
function lineChart(all, write, name) {
  const shown = all.slice(-MAX_POINTS);
  if (shown.length < 2) {
    return h("p.quiet", {}, "Con otro repostaje aquí verás cómo cambia.");
  }
  const values = shown.map(({ value }) => value);
  const said = h("p.said", { "aria-live": "polite" });
  const canvas = h("div");
  const choose = (index) => {
    said.replaceChildren(h("b", {}, write(values[index])), h("small", {}, showDay(shown[index].day)));
    canvas.replaceChildren(drawing(values, index));
    slider.setAttribute("aria-valuetext", `${showDay(shown[index].day)}: ${write(values[index])}`);
  };
  const last = shown.length - 1;
  // Some phones only move it by dragging, so the finger is followed too.
  const click = ({ target, clientX, detail }) => {
    const { left, width } = target.getBoundingClientRect();
    if (detail && width) {
      target.value = Math.round(((clientX - left) / width) * last);
      choose(Number(target.value));
    }
  };
  const input = ({ target }) => choose(Number(target.value));
  const slider = h("input", { type: "range", min: 0, max: last, value: last, "aria-label": name, input, click });
  choose(last);
  const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
  return [
    said,
    h("div.plot", {}, canvas, slider),
    h("p.ends", {}, h("small", {}, showDay(shown[0].day)), h("small", {}, showDay(shown[last].day))),
    h("small", {}, `La línea de puntos es la media: ${write(mean)}. Toca el gráfico para ver cada repostaje.`),
  ];
}

const CHARTS = {
  Consumo: (fills) =>
    lineChart(
      fills.filter(({ trip }) => trip).map(({ day, trip }) => ({ day, value: rateOf(trip) })),
      (value) => eachHundred(show(Math.round(value * 10), 1)),
      "Consumo de cada repostaje",
    ),
  Precio: (fills) =>
    lineChart(
      fills.filter(priceOf).map((fill) => ({ day: fill.day, value: priceOf(fill) })),
      (value) => `${show(Math.round(value), 3)}${NO_BREAK_SPACE}€ el litro`,
      "Precio del litro en cada repostaje",
    ),
  Kilómetros: (fills) => dotChart(kilometersChart(fills), "km", ""),
};
// The one chosen stays when the screen is drawn again.
let chosen = "Consumo";

function charts(fills) {
  const box = h("div.results");
  const buttons = Object.keys(CHARTS).map((name) => h("button.pill", { type: "button", click: () => choose(name) }, name));
  const choose = (name) => {
    chosen = name;
    buttons.forEach((button) => button.setAttribute("aria-pressed", button.textContent === name));
    box.replaceChildren(...[CHARTS[name](fills)].flat());
  };
  choose(chosen);
  return h("section.card", {}, h("h2", {}, "Gráficos"), h("div.pills.three", {}, buttons), box);
}

/* Refuelings */

// Says why a refueling has no consumption of its own.
function whyUnknown({ km, hundredths, is_full: isFull }) {
  if (!hundredths) {
    return ["Sin litros", "Ábrelo y escríbelos para saber cuánto gastaste."];
  }
  if (!km) {
    return ["Sin kilómetros", "Sus litros se suman al repostaje siguiente."];
  }
  return isFull ? ["Depósito lleno", "Desde aquí empezamos a contar."] : ["Sin llenar", "Sus litros se suman al repostaje siguiente."];
}

function refueling(fill, odd) {
  const { code, day, trip, since, hundredths, cents } = fill;
  const [value, reason] = trip ? [eachHundred(per100Km([trip]))] : whyUnknown(fill);
  const price = priceOf(fill);
  const bought = [hundredths && `${show(hundredths, 2)}${NO_BREAK_SPACE}L`, price && `${show(price, 3)}${NO_BREAK_SPACE}€ el litro`];
  return h(
    "li",
    {},
    h(
      "a.fill",
      { href: `/gastos/${code}` },
      h("span.ends", {}, h("span", {}, showDay(day)), h("b", {}, value)),
      h("span.ends", {}, h("small", {}, since ? `${show(since)}${NO_BREAK_SPACE}km desde el anterior` : reason), h("small", {}, euros(cents))),
      h("small", {}, bought.filter(Boolean).join(" · ")),
      since && reason && h("small", {}, reason),
      odd !== 0 && tag(`Un ${Math.abs(odd)}${NO_BREAK_SPACE}% ${odd > 0 ? "más" : "menos"} de lo normal`, "span.tag.calm"),
    ),
  );
}

function refuelingList(fills) {
  const odd = oddities(fills);
  const rows = fills.map((fill, index) => refueling(fill, odd[index])).reverse();
  const list = h("ul.list", {}, rows.slice(0, SHOWN_FILLS));
  const more = () => {
    list.append(...rows.slice(SHOWN_FILLS));
    button.remove();
    // Whoever does not use the finger goes on where the list grew.
    rows[SHOWN_FILLS].firstChild.focus({ preventScroll: true });
  };
  const button = h("button.secondary", { type: "button", click: more }, `Ver los ${rows.length} repostajes`);
  return h("section", {}, h("h2", {}, "Repostajes"), list, rows.length > SHOWN_FILLS && button);
}

/* The screen */

function kilometerCard(cost) {
  return h(
    "section.card",
    {},
    h("h2", {}, "Cada kilómetro te cuesta"),
    big(perKm(cost)),
    h("p", {}, `Has pagado ${euros(cost.cents)} en ${show(cost.km)}${NO_BREAK_SPACE}km, desde el ${showDay(cost.since)}. No contamos la compra.`),
    cost.days < ALMOST_A_YEAR && h("p.quiet", {}, "Aún no hay un año de datos: lo que se paga una vez al año, como el seguro, puede cambiar mucho esta cifra."),
    h("h3", {}, `Cada 100${NO_BREAK_SPACE}km son ${euros(cost.each)}`),
    bars(cost.groups, (name) => name),
  );
}

function usedCard(used, cost) {
  const facts = cost && [
    ["Kilómetros", show(cost.km)],
    ["Litros", show(cost.hundredths, 2)],
  ];
  return h(
    "section.card",
    {},
    h("h2", {}, "Gasta de media"),
    big(`${used}${NO_BREAK_SPACE}L`),
    h("p", {}, `cada 100${NO_BREAK_SPACE}km, en los últimos doce meses`),
    facts && h("dl.lines", {}, facts.map(([name, value]) => h("div", {}, h("dt", {}, name), h("dd", {}, value)))),
  );
}

const explanation = () =>
  h(
    "details",
    {},
    h("summary.button.secondary", {}, "Ver cómo lo calculamos"),
    h(
      "div.card",
      {},
      h("p", {}, h("b", {}, "Consumo: "), "los litros que echas para llenar el depósito, entre los kilómetros desde la última vez que lo llenaste."),
      h("p", {}, h("b", {}, "Lo normal: "), `te avisamos si un repostaje se aleja más de un ${ODD_PERCENT}${NO_BREAK_SPACE}% de lo que suele gastar.`),
      h("p", {}, h("b", {}, "Coste por kilómetro: "), "lo que has pagado entre el primer y el último gasto con kilómetros de los últimos doce meses, sin contar la compra."),
    ),
  );

export function costs({ vehicles, expenses, params: [code] }) {
  const vehicle = vehicles.find((v) => v.code === code);
  if (!vehicle) {
    return null;
  }
  const own = paid(expenses.filter((e) => e.vehicle === code));
  const fills = refuelings(own);
  const cost = realCost(own);
  const used = usedIn(own);
  const missing = hasTank(vehicle) && h(
    "section.card",
    {},
    h("h2", {}, "Todavía faltan datos"),
    h("p", {}, NO_REFUELINGS),
    h("a.button", { href: `/apuntar/${code}/repostaje` }, "Apuntar repostaje"),
  );
  return {
    title: "Consumo y costes",
    back: `/vehiculos/${code}`,
    tab: "/vehiculos",
    body: [
      vehicleLine(vehicle),
      cost && kilometerCard(cost),
      used ? usedCard(used, cost) : missing,
      fills.length > 1 && charts(fills),
      fills.length > 0 && refuelingList(fills),
      (cost || used) && explanation(),
    ],
  };
}
