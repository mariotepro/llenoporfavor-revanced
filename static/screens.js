// Screens that show what is saved. Each one returns its title, what it contains and how to leave it.

import { catalog, groupOf, KIND_GROUPS, nameOf } from "./catalog.js";
import { inServer } from "./copy.js";
import { costCard, NO_REFUELINGS, perKm, realCost, usedIn } from "./costs.js";
import { arrow, h, icon, spoken } from "./dom.js";
import {
  addUp,
  chart,
  daysLeft,
  euros,
  literPrices,
  matches,
  MONTH_DAYS,
  show,
  showDay,
  showMonth,
  spentIn,
  today,
  total,
  versusLastMonth,
  YEAR_DAYS,
} from "./figures.js";
import { changeInspection, changeInsurance, changeNotes, changePart } from "./garage.js";
import {
  bars,
  big,
  chartCard,
  dotChart,
  dueList,
  duesOf,
  entry,
  expenseList,
  link,
  plate,
  searchBox,
  SOON_DAYS,
  soonTag,
  titleOf,
  vehicleFilter,
  when,
} from "./parts.js";
import { banner, photoButton, picture } from "./picture.js";

const SHOWN_AT_START = 3;
const SHOWN_DUES = 3;
const TOPICS = { combustible: "Combustible", mantenimiento: "Mantenimiento", papeles: "Papeles", ruta: "En ruta" };
const NO_EXPENSES = "Todavía no hay ninguno. Pulsa «Apuntar» para añadir el primero.";

const card = (...children) => h("div.card", {}, children);
const upkeep = (expenses) => expenses.filter((e) => groupOf(e.kind) === "upkeep");
const quiet = (text) => h("p.quiet", {}, text);
const only = (expenses, kinds) => expenses.filter((e) => kinds.includes(e.kind));

/* Start */

function draftName({ answer, photos: { length } }) {
  const { kind, amount } = answer?.values ?? {};
  if (kind) {
    return [nameOf(kind), amount && `${amount}\u00a0€`].filter(Boolean).join(" · ");
  }
  return length === 1 ? "Gasto con 1 foto" : `Gasto con ${length} fotos`;
}

function draftCard(draft, { discard }) {
  const day = new Date(draft.at).toLocaleDateString("es", { day: "numeric", month: "short" });
  return h(
    "li.card.todo",
    {},
    h("span", {}, h("b", {}, draftName(draft)), h("small", {}, `${day} · ${draft.name} · Sin guardar`)),
    h(
      "div.pair",
      {},
      h("a.button", { href: `/revisar/${draft.id}` }, "Revisar gasto"),
      h("button.secondary", { type: "button", click: () => discard(draft) }, "Descartar"),
    ),
  );
}

function dueCard({ vehicle: v, name, day, left }) {
  return h(
    "li.card.todo",
    {},
    soonTag(left),
    h("span", {}, h("b", {}, `${name} de ${v.name}: ${when(left)}`), h("small", {}, showDay(day))),
    h("a.button.secondary", { href: `/vehiculos/${v.code}` }, `Ver ${v.name}`),
  );
}

// What waits for the person: what ends soon and the expenses half done.
function pending(dues, drafts, actions) {
  const started = drafts.filter(({ photos, answer }) => photos.length > 0 || answer);
  const cards = [...dues.map(dueCard), ...started.map((draft) => draftCard(draft, actions))];
  return cards.length > 0 && h("section", {}, h("h2", {}, "Pendiente"), h("ul.todos", {}, cards));
}

function conflictCard(count) {
  const text = count === 1 ? "Un dato es distinto" : `${count} datos son distintos`;
  return (
    count > 0 &&
    card(
      h("h2", {}, "Elige con qué te quedas"),
      h("p", {}, `${text} en este móvil y en el servidor. No hemos cambiado nada.`),
      h("a.button", { href: "/diferencias" }, "Ver y elegir"),
    )
  );
}

function spending(expenses) {
  const month = today().slice(0, 7);
  const versus = versusLastMonth(expenses);
  return card(
    h("p", {}, "Este mes llevas"),
    big(euros(total(expenses.filter((e) => e.day.startsWith(month))))),
    versus && h("p", {}, h("b", {}, versus[0]), ` que en ${versus[1]} a estas alturas`),
    dotChart(chart(expenses)),
  );
}

export function home({ vehicles, expenses, drafts, copy, actions }) {
  const dues = duesOf(vehicles);
  const soon = dues.filter(({ left }) => left < SOON_DAYS);
  const later = dues.slice(soon.length, soon.length + SHOWN_DUES);
  const first = card(
    h("h2", {}, `Hola, ${copy.user.name}`),
    h("p", {}, "Añade tu primer vehículo para empezar a apuntar gastos."),
    h("a.button", { href: "/vehiculos/nuevo" }, "Añadir vehículo"),
  );
  const summary = [
    spending(expenses),
    pending(soon, drafts, actions),
    h(
      "section",
      {},
      h("h2", {}, "Últimos gastos"),
      expenses.length
        ? [expenseList(expenses.slice(0, SHOWN_AT_START), vehicles), link("/gastos", "Ver todos los gastos")]
        : h("p", {}, NO_EXPENSES),
    ),
    later.length > 0 && h("section", {}, h("h2", {}, "Más adelante"), dueList(later)),
  ];
  return {
    title: "Lleno, por favor",
    section: "/",
    body: [
      conflictCard(copy.changes.filter((change) => change.problem).length),
      vehicles.length ? summary : first,
    ],
  };
}

/* Expenses */

function switchedOn(vehicles, query) {
  const asked = new Set(query.getAll("vehiculo"));
  const on = vehicles.map((v) => v.code).filter((code) => asked.has(code));
  return new Set(on.length ? on : vehicles.map((v) => v.code));
}

function address(path, codes, others = {}) {
  const query = new URLSearchParams([...Object.entries(others), ...codes.map((code) => ["vehiculo", code])]).toString();
  return query ? `${path}?${query}` : path;
}

function byMonth(expenses, vehicles, text) {
  const months = [...new Set(expenses.map((e) => e.day.slice(0, 7)))];
  return months.map((month) => {
    const some = expenses.filter((e) => e.day.startsWith(month));
    const title = h("h2.ends", {}, h("span", {}, showMonth(month)), h("span", {}, euros(total(some))));
    return h("section", {}, title, expenseList(some, vehicles, text));
  });
}

function found(expenses, vehicles, text, isFiltered) {
  if (!expenses.length) {
    return [h("p", {}, isFiltered ? "No hay gastos que coincidan. Prueba con otra palabra o enciende más vehículos." : NO_EXPENSES)];
  }
  const count = `${expenses.length} ${expenses.length === 1 ? "gasto" : "gastos"}`;
  const sum = h("p.ends.quiet", {}, h("span", {}, count), h("b", {}, euros(total(expenses))));
  return [isFiltered && sum, ...byMonth(expenses, vehicles, text)].filter(Boolean);
}

const textOf = (e) => [nameOf(e.kind), e.work, e.place, e.note].join("\n");

// What was searched stays while the vehicles are switched on and off.
let wanted = "";

export function expenses({ vehicles, expenses: all, query }) {
  const on = switchedOn(vehicles, query);
  const names = new Map(vehicles.map((v) => [v.code, v.name]));
  const results = h("div.results");
  const search = () => {
    const text = wanted.trim();
    const some = all.filter((e) => on.has(e.vehicle) && matches(`${textOf(e)}\n${names.get(e.vehicle)}`, text));
    results.replaceChildren(...found(some, vehicles, text, text || on.size < vehicles.length));
  };
  const type = (text) => {
    wanted = text;
    search();
  };
  search();
  const month = today().slice(0, 7);
  const recent = all.filter((e) => on.has(e.vehicle) && e.day.startsWith(month));
  return {
    title: "Gastos",
    section: "/gastos",
    body: [
      h("section", {}, h("p.quiet", {}, "Este mes"), big(euros(total(recent)))),
      searchBox("Buscar gastos", "Pieza, sitio o tipo de gasto", wanted, type),
      vehicleFilter(vehicles, on, (codes) => address("/gastos", codes)),
      results,
    ],
  };
}

/* Statistics */

// What each vehicle uses and costs. It opens its own screen.
function usedList(expenses, vehicles) {
  const rows = vehicles.map((v) => {
    const own = expenses.filter((e) => e.vehicle === v.code);
    const used = usedIn(own);
    const cost = realCost(own);
    return entry({
      href: `/vehiculos/${v.code}/costes`,
      art: v,
      title: v.name,
      under: used ? `${used} L cada 100\u00a0km` : "Falta otro depósito lleno",
      value: cost && perKm(cost),
      below: cost && "por km",
    });
  });
  return h("ul.list", {}, rows);
}

function literTitle(change) {
  const cents = Math.round(Math.abs(change) / 10);
  if (!cents) {
    return "El litro cuesta casi lo mismo";
  }
  return `El litro ha ${change > 0 ? "subido" : "bajado"} ${cents} ${cents === 1 ? "céntimo" : "céntimos"}`;
}

function literCard(fills, vehicles) {
  const { last, first } = literPrices(fills);
  const price = (one) => `${show(one.price, 3)}\u00a0€`;
  const name = (one) => vehicles.find((v) => v.code === one.vehicle).name;
  return (
    last &&
    card(
      h("h2", {}, first ? literTitle(last.price - first.price) : "El último litro costó"),
      big(price(last)),
      h("p", {}, `${showDay(last.day)} · ${name(last)}`),
      first && h("p", {}, `Antes costaba ${price(first)}: ${showDay(first.day)} · ${name(first)}`),
    )
  );
}

function byVehicle(expenses, vehicles) {
  const sums = addUp(expenses, "vehicle");
  const name = (code) => vehicles.find((v) => v.code === code).name;
  return sums.length > 1 && card(h("h2", {}, "Por vehículo"), bars(sums, name));
}

function history(title, expenses, vehicles) {
  return expenses.length > 0 && h("section", {}, h("h2", {}, title), expenseList(expenses, vehicles));
}

function fuelCost(title, fills) {
  const periods = [
    ["Últimos 30 días", MONTH_DAYS],
    ["Últimos 12 meses", YEAR_DAYS],
  ];
  const figures = periods.map(([name, days]) => h("div", {}, h("p", {}, name), big(euros(spentIn(fills, days)))));
  return card(h("h2", {}, title), h("div.costs", {}, figures));
}

// A liter of one fuel says nothing about the price of another.
function byFuel(fills, expenses, vehicles) {
  const used = new Set(vehicles.filter((v) => fills.some((e) => e.vehicle === v.code)).map((v) => v.fuel));
  return catalog.fuels.map((fuel) => {
    const users = vehicles.filter((v) => v.fuel === fuel && fills.some((e) => e.vehicle === v.code));
    const own = fills.filter((e) => users.some((v) => v.code === e.vehicle));
    return own.length > 0 && h(
      "section",
      {},
      h("h2", {}, fuel),
      // With only one fuel, it would be the total again.
      used.size > 1 && fuelCost("Coste", own),
      usedList(expenses, users),
      literCard(own, users),
    );
  });
}

function fuelFigures(expenses, vehicles) {
  const fills = only(expenses, ["repostaje"]);
  return [
    fills.length ? [fuelCost("Coste total", fills), byFuel(fills, expenses, vehicles)] : quiet(NO_REFUELINGS),
    chartCard(fills),
    byVehicle(fills, vehicles),
    history("Repostajes", fills, vehicles),
  ];
}

function groupFigures(expenses, vehicles, title = "Gastos") {
  const sums = addUp(expenses, "kind");
  return [
    card(h("p", {}, "En total"), big(euros(total(expenses)))),
    chartCard(expenses),
    sums.length > 0 && card(h("h2", {}, "Por tipo"), bars(sums, nameOf)),
    byVehicle(expenses, vehicles),
    history(title, expenses, vehicles),
  ];
}

const FIGURES = {
  combustible: fuelFigures,
  mantenimiento: (expenses, vehicles) => groupFigures(upkeep(expenses), vehicles, "Historial"),
  papeles: (expenses, vehicles) => groupFigures(only(expenses, KIND_GROUPS.Papeles), vehicles),
  ruta: (expenses, vehicles) => groupFigures(only(expenses, KIND_GROUPS["En ruta"]), vehicles),
};

export function statistics({ vehicles, expenses: all, query }) {
  const on = switchedOn(vehicles, query);
  const topic = Object.hasOwn(TOPICS, query.get("ver") ?? "") ? query.get("ver") : "combustible";
  const codes = on.size < vehicles.length ? [...on] : [];
  const tabs = Object.entries(TOPICS).map(([key, name]) => {
    const href = address("/estadisticas", codes, { ver: key });
    return h("a", { href, "aria-current": key === topic && "true", "data-replace": true }, name);
  });
  return {
    title: "Estadísticas",
    section: "/estadisticas",
    body: [
      h("p.tabs", {}, tabs),
      vehicleFilter(vehicles, on, (codes) => address("/estadisticas", codes, { ver: topic })),
      FIGURES[topic](
        all.filter((e) => on.has(e.vehicle)),
        vehicles,
      ),
    ],
  };
}

/* Vehicles */

function vehicleCard(v) {
  const [due] = duesOf([v]);
  return h(
    "a.card.vehicle",
    { href: `/vehiculos/${v.code}` },
    // Its name is next to it, so the photo has nothing to add for whoever cannot see it.
    v.photo ? picture(v, "", () => icon(v.icon, v.color)) : icon(v.icon, v.color),
    h(
      "span",
      {},
      h("b.name", {}, v.name),
      v.plate && plate(v.plate),
      v.last_km > 0 && h("small", {}, `${show(v.last_km)} km`),
      h("small", {}, due ? `${due.name}: ${when(due.left)}` : "Sin fechas de seguro ni ITV"),
      due && soonTag(due.left),
    ),
    arrow(),
  );
}

export function vehicles({ vehicles: mine }) {
  return {
    title: "Vehículos",
    section: "/vehiculos",
    body: [
      mine.length ? mine.map(vehicleCard) : h("p", {}, "Todavía no has añadido ninguno."),
      link("/vehiculos/nuevo", "Añadir vehículo"),
    ],
  };
}

const touch = (kind, click, ...children) => h(`button.${kind}`, { type: "button", click }, children);
const pencil = () => [icon("pencil"), spoken("Cambiar")];

function countdown(left) {
  return left <= 0 ? h("b", {}, when(left)) : [big(show(left)), h("b", {}, left === 1 ? "día" : "días")];
}

// Says how many days are left, and it is touched to change it.
function dateCard(name, day, click, ...details) {
  const left = day && daysLeft(day);
  const known = day && [countdown(left), h("small", {}, left < 0 ? showDay(day) : `Hasta el ${showDay(day)}`)];
  return touch(
    "card.due",
    click,
    h("span.cap", {}, h("span", {}, name), pencil()),
    known || h("b", {}, "Añadir fecha"),
    details.filter(Boolean).map((detail) => h("small", {}, detail)),
    day && soonTag(left),
  );
}

function technicalSheet(v, actions) {
  const facts = v.parts.map(([part, detail], position) =>
    h("li", {}, touch("fact", () => changePart(v, actions, position), h("small", {}, part), h("b", {}, detail), pencil())),
  );
  const isFull = facts.length >= catalog.limits.parts;
  return h(
    "section",
    {},
    h("h2", {}, "Ficha"),
    facts.length ? h("ul.list", {}, facts) : quiet("Apunta aquí el aceite, las bombillas o los neumáticos que lleva."),
    !isFull && touch("secondary", () => changePart(v, actions), "Añadir dato"),
  );
}

function notes(v, actions) {
  return h(
    "section",
    {},
    h("h2", {}, "Notas"),
    v.notes && h("p.card.note", {}, v.notes),
    touch("secondary", () => changeNotes(v, actions), v.notes ? "Cambiar nota" : "Escribir nota"),
  );
}

function searchableHistory(history, vehicles) {
  const results = h("div.results");
  const search = (text) => {
    const some = history.filter((e) => matches(textOf(e), text));
    results.replaceChildren(
      some.length ? expenseList(some, vehicles, text) : quiet("No hay mantenimientos que coincidan. Prueba con otra palabra."),
    );
  };
  search("");
  return [searchBox("Buscar en el historial", "Pieza, trabajo o sitio", "", search), results];
}

export function vehicle({ vehicles: mine, expenses: all, params: [code], actions }) {
  const v = mine.find((one) => one.code === code);
  if (!v) {
    return null;
  }
  const own = all.filter((e) => e.vehicle === code);
  const work = upkeep(own);
  return {
    title: v.name,
    back: "/vehiculos",
    edit: `/vehiculos/${code}/cambiar`,
    tab: "/vehiculos",
    body: [
      v.photo && banner(v, actions),
      h(
        "div.vehicle.main",
        {},
        h("div.drawn", {}, icon(v.icon, v.color), !v.photo && photoButton(v, actions, "Añadir foto")),
        h(
          "span",
          {},
          v.last_km > 0 && h("span.line", {}, big(show(v.last_km)), h("b", {}, "km")),
          v.plate && plate(v.plate),
          h("small", {}, v.fuel),
        ),
      ),
      h("a.button", { href: `/apuntar/${code}` }, "Apuntar gasto"),
      h(
        "div.pair",
        {},
        dateCard("Seguro", v.insurance_due, () => changeInsurance(v, actions), v.insurer, v.policy && `Póliza ${v.policy}`),
        dateCard("ITV", v.inspection_due, () => changeInspection(v, actions)),
      ),
      costCard(v, own),
      technicalSheet(v, actions),
      notes(v, actions),
      h(
        "section",
        {},
        h("h2", {}, "Historial"),
        work.length ? searchableHistory(work, mine) : quiet("Aquí verás los mantenimientos que apuntes, con sus kilómetros."),
      ),
      h(
        "section",
        {},
        h("h2.ends", {}, h("span", {}, "Total gastado"), h("span", {}, euros(total(own)))),
        v.bought_on && quiet(`Desde que lo compraste: ${showDay(v.bought_on)}.`),
        link(address("/gastos", mine.length > 1 ? [code] : []), "Ver todos sus gastos"),
      ),
    ],
  };
}

export function chooseVehicle({ vehicles: mine }) {
  const tiles = mine.map((v) => h("a.card", { href: `/apuntar/${v.code}` }, icon(v.icon, v.color), h("b", {}, v.name)));
  return mine.length
    ? { title: "¿De qué vehículo?", back: "/", body: h("div.tiles", {}, tiles) }
    : { goTo: "/vehiculos/nuevo" };
}

/* The same changed in two places */

const amount = (value) => (value === null ? "" : euros(value));
const count = (value) => (value === null ? "" : show(value));
const date = (value) => (value ? showDay(value) : "");
const same = (value) => value;
const FIELDS = {
  name: ["Nombre", same],
  icon: ["Dibujo", (value) => catalog.vehicles[value]],
  color: ["Color", (value) => catalog.colors[value][0]],
  plate: ["Matrícula", same],
  fuel: ["Combustible", same],
  bought_on: ["Lo compraste el", date],
  inspection_due: ["La ITV vence el", date],
  insurance_due: ["El seguro vence el", date],
  insurer: ["Aseguradora", same],
  policy: ["Póliza", same],
  parts: ["Ficha", (pairs) => pairs.map((pair) => pair.join(": ")).join("\n")],
  notes: ["Notas", same],
  kind: ["Tipo de gasto", nameOf],
  day: ["Fecha", date],
  cents: ["Importe", amount],
  km: ["Kilómetros", count],
  hundredths: ["Litros", (value) => (value === null ? "" : show(value, 2))],
  price: ["€ por litro", (value) => (value === null ? "" : show(value, 3))],
  is_full: ["Depósito lleno", (value) => (value ? "Sí" : "No")],
  work: ["Qué se ha hecho", same],
  place: ["Sitio", same],
  note: ["Nota", same],
  photo: ["Foto", (value) => (value ? "Con foto" : "Sin foto")],
  photos: ["Fotos", (codes = []) => show(codes.length)],
};

function differences(mine, other) {
  const texts = Object.entries(FIELDS)
    .filter(([field]) => field in mine)
    .map(([field, [name, write]]) => [name, write(mine[field]), write(other[field])]);
  return texts
    .filter(([, here, there]) => here !== there)
    .map(([name, here, there]) =>
      h(
        "div",
        {},
        h("h3", {}, name),
        h("p.note", {}, h("small", {}, "En este móvil: "), here || "vacío"),
        h("p.note", {}, h("small", {}, "En el servidor: "), there || "vacío"),
      ),
    );
}

function explain(change, other, hasVehicle) {
  if (change.problem === "wrong") {
    return ["El servidor no ha aceptado este dato. Ábrelo y cámbialo, o descártalo.", null, "Descartar"];
  }
  if (!hasVehicle) {
    return ["Has borrado su vehículo en otro móvil, así que ya no se puede guardar.", null, "Descartar"];
  }
  if (!change.value) {
    return ["Lo borraste en este móvil, pero antes había cambiado en otro.", "Borrarlo", "No borrarlo"];
  }
  if (!other) {
    return ["Lo cambiaste en este móvil, pero está borrado en otro.", "Guardarlo", "Borrarlo"];
  }
  return ["Lo has cambiado en dos móviles.", "Guardar lo de este móvil", "Guardar lo del servidor"];
}

function conflict(change, { copy, vehicles: mine, actions }) {
  const other = inServer(copy, change);
  const { type, code, value } = change;
  const record = value ?? other;
  const isVehicle = type === "vehicle";
  const hasVehicle = isVehicle || mine.some((v) => v.code === record.vehicle);
  const [text, keep, leave] = explain(change, other, hasVehicle);
  return card(
    h("h2", {}, isVehicle ? record.name : `${titleOf(record)} · ${showDay(record.day)}`),
    h("p", {}, text),
    value && other && differences(value, other),
    keep && h("button", { type: "button", click: () => actions.settle(change, true) }, keep),
    change.problem === "wrong" && value && link(isVehicle ? `/vehiculos/${code}/cambiar` : `/gastos/${code}`, "Abrir"),
    h("button.secondary", { type: "button", click: () => actions.settle(change, false) }, leave),
  );
}

export function conflicts(context) {
  const waiting = context.copy.changes.filter((change) => change.problem);
  const cards = waiting.map((change) => conflict(change, context));
  return {
    title: "Elige con qué te quedas",
    back: "/",
    body: cards.length ? cards : h("p", {}, "Ya está todo igual en todas partes."),
  };
}

/* About */

export function about() {
  return {
    title: "Acerca de",
    back: "/",
    body: card(
      h("h2", {}, "Lleno, por favor"),
      h("p", {}, `Versión ${catalog.version}`),
      h("small", {}, "Es la que usa este móvil. Si hay una nueva, se descarga sola con cobertura y la verás al cerrar la app y volver a abrirla."),
    ),
  };
}
