// Screens that show what is saved. Each one returns its title, what it contains and how to leave it.

import { catalog, groupOf, nameOf } from "./catalog.js";
import { inServer } from "./copy.js";
import { h, icon, spoken } from "./dom.js";
import {
  addUp,
  chart,
  consumption,
  daysLeft,
  euros,
  matches,
  paid,
  per100Km,
  show,
  showDay,
  showMonth,
  today,
  total,
  versusLastMonth,
} from "./figures.js";
import { changeInspection, changeInsurance, changeNotes, changePart } from "./garage.js";
import {
  bars,
  big,
  dotChart,
  dueList,
  duesOf,
  expenseList,
  link,
  plate,
  searchBox,
  SOON_DAYS,
  titleOf,
  vehicleFilter,
  when,
} from "./parts.js";

const SHOWN_AT_START = 4;
const SHOWN_DUES = 3;
const YEAR_DAYS = 365;
const TOPICS = { combustible: "Combustible", mantenimiento: "Mantenimiento", seguro: "Seguro" };
const NO_EXPENSES = "Todavía no hay ninguno. Pulsa el + para apuntar el primero.";

const card = (...children) => h("div.card", {}, children);
const upkeep = (expenses) => expenses.filter((e) => groupOf(e.kind) === "upkeep");
const urgent = (left) => (left < SOON_DAYS ? "small.urgent" : "small");

/* Start */

function draftName({ answer, photos: { length } }) {
  const { kind, amount } = answer?.values ?? {};
  if (kind) {
    return [nameOf(kind), amount && `${amount}\u00a0€`].filter(Boolean).join(" · ");
  }
  return length === 1 ? "Gasto con 1 foto" : `Gasto con ${length} fotos`;
}

function draftList(drafts, { discard }) {
  const started = drafts.filter(({ photos, answer }) => photos.length > 0 || answer);
  const rows = started.map((draft) => {
    const day = new Date(draft.at).toLocaleDateString("es", { day: "numeric", month: "short" });
    const click = ({ target }) => {
      if (target.matches(".danger")) {
        discard(draft.id);
      }
      target.className = "danger";
      target.textContent = "Sí, descartar";
    };
    return h(
      "li.waiting",
      {},
      h("span.what", {}, h("span", {}, draftName(draft)), h("small", {}, `${day} · ${draft.name}`)),
      h("a.button", { href: `/revisar/${draft.id}` }, "Revisar gasto"),
      h("button.secondary", { type: "button", click }, "Descartar"),
    );
  });
  return rows.length > 0 && h("section", {}, h("h2", {}, "Por revisar"), h("ul.list", {}, rows));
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
  const dues = duesOf(vehicles).slice(0, SHOWN_DUES);
  const first = card(
    h("h2", {}, `Hola, ${copy.user.name}`),
    h("p", {}, "Añade tu primer vehículo para empezar a apuntar gastos."),
    h("a.button", { href: "/vehiculos/nuevo" }, "Añadir vehículo"),
  );
  const summary = [
    spending(expenses),
    dues.length > 0 && [h("h2", {}, "Lo próximo"), dueList(dues)],
    h("h2", {}, "Últimos gastos"),
    expenses.length ? expenseList(expenses.slice(0, SHOWN_AT_START), vehicles) : h("p", {}, NO_EXPENSES),
  ];
  return {
    title: "Lleno, por favor",
    section: "/",
    body: [
      conflictCard(copy.changes.filter((change) => change.problem).length),
      draftList(drafts, actions),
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
    return [h("p", {}, isFiltered ? "No hay gastos que coincidan. Prueba con otra palabra u otro vehículo." : NO_EXPENSES)];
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

function fuelFigures(expenses, vehicles) {
  const fills = expenses.filter((e) => e.kind === "repostaje");
  const measured = paid(fills).filter((e) => e.hundredths);
  const hundredths = measured.reduce((sum, e) => sum + e.hundredths, 0);
  const trips = vehicles.flatMap((v) => consumption(fills.filter((e) => e.vehicle === v.code)));
  const used = per100Km(trips);
  // Cents for each hundredth of a liter are euros for each liter.
  const liter = hundredths ? show(Math.round((total(measured) * 1000) / hundredths), 3) : "–";
  return [
    h(
      "div.pair",
      {},
      card(big(used ?? "–"), h("small", {}, "litros cada 100\u00a0km")),
      card(big(liter), h("small", {}, "€ por litro, de media")),
    ),
    !used && h("p.quiet", {}, "Para saber cuánto gastas, apunta dos depósitos llenos con sus kilómetros."),
    card(h("h2", {}, "Gasto en combustible"), dotChart(chart(fills))),
    fills.length > 0 && [h("h2", {}, "Repostajes"), expenseList(fills, vehicles)],
  ];
}

function workFigures(expenses, vehicles, on) {
  const work = upkeep(expenses);
  const sums = addUp(work, "kind");
  const name = (code) => vehicles.find((v) => v.code === code).name;
  return [
    card(h("p", {}, "En total"), big(euros(total(work)))),
    sums.length > 0 && [
      card(h("h2", {}, "Por tipo"), bars(sums, nameOf)),
      on.size > 1 && card(h("h2", {}, "Por vehículo"), bars(addUp(work, "vehicle"), name)),
    ],
    work.length > 0 && [h("h2", {}, "Historial"), expenseList(work, vehicles)],
  ];
}

function insuranceFigures(expenses, vehicles) {
  const receipts = expenses.filter((e) => e.kind === "seguro");
  const lastYear = receipts.filter((e) => daysLeft(e.day) > -YEAR_DAYS);
  return [
    card(h("p", {}, "Últimos 12 meses"), big(euros(total(lastYear)))),
    receipts.length > 0 && [h("h2", {}, "Recibos"), expenseList(receipts, vehicles)],
  ];
}

const FIGURES = { combustible: fuelFigures, mantenimiento: workFigures, seguro: insuranceFigures };

export function statistics({ vehicles, expenses: all, query }) {
  const on = switchedOn(vehicles, query);
  const topic = Object.hasOwn(TOPICS, query.get("ver") ?? "") ? query.get("ver") : "combustible";
  const only = on.size < vehicles.length ? [...on] : [];
  const tabs = Object.entries(TOPICS).map(([key, name]) => {
    const href = address("/estadisticas", only, { ver: key });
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
        on,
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
    icon(v.icon, v.color),
    h(
      "span",
      {},
      h("b.name", {}, v.name),
      v.plate && plate(v.plate),
      v.last_km > 0 && h("small", {}, `${show(v.last_km)} km`),
      due && h(urgent(due.left), {}, `${due.name}: ${when(due.left)}`),
    ),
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
  if (left <= 0) {
    return h("b.urgent", {}, when(left));
  }
  const number = big(show(left));
  number.classList.toggle("urgent", left < SOON_DAYS);
  return [number, h("b", {}, left === 1 ? "día" : "días")];
}

// Says how many days are left, and it is touched to change it.
function dueCard(name, day, click, ...details) {
  const known = day && [countdown(daysLeft(day)), h("small", {}, showDay(day))];
  return touch(
    "card.due",
    click,
    h("span.cap", {}, h("span", {}, name), pencil()),
    known || h("b.empty", {}, "Añadir fecha"),
    details.filter(Boolean).map((detail) => h("small", {}, detail)),
  );
}

function technicalSheet(v, actions) {
  const facts = v.parts.map(([part, detail], position) =>
    h("li", {}, touch("fact", () => changePart(v, actions, position), h("small", {}, part), h("b", {}, detail), pencil())),
  );
  const more = h("li", {}, touch("fact", () => changePart(v, actions), h("b", {}, "Añadir dato"), icon("add")));
  return h("ul.list", {}, facts, v.parts.length < catalog.limits.parts && more);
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

const quiet = (text) => h("p.quiet", {}, text);

export function vehicle({ vehicles: mine, expenses: all, params: [code], actions }) {
  const v = mine.find((one) => one.code === code);
  if (!v) {
    return null;
  }
  const own = all.filter((e) => e.vehicle === code);
  const history = upkeep(own);
  return {
    title: v.name,
    back: "/vehiculos",
    edit: `/vehiculos/${code}/cambiar`,
    body: [
      h(
        "div.vehicle.main",
        {},
        icon(v.icon, v.color),
        h(
          "span",
          {},
          v.last_km > 0 && h("span.line", {}, big(show(v.last_km)), h("b", {}, "km")),
          v.plate && plate(v.plate),
          h("small", {}, v.fuel),
        ),
      ),
      h(
        "div.pair",
        {},
        dueCard("Seguro", v.insurance_due, () => changeInsurance(v, actions), v.insurer, v.policy && `Póliza ${v.policy}`),
        dueCard("ITV", v.inspection_due, () => changeInspection(v, actions)),
      ),
      h("a.button", { href: `/apuntar/${code}` }, "Apuntar gasto"),
      h("h2", {}, "Ficha"),
      technicalSheet(v, actions),
      h("h2", {}, "Notas"),
      touch(
        "card.noted",
        () => changeNotes(v, actions),
        h(v.notes ? "span.note" : "span.note.empty", {}, v.notes || "Escribe lo que quieras recordar"),
        pencil(),
      ),
      h("h2", {}, "Historial"),
      history.length
        ? searchableHistory(history, mine)
        : quiet("Aquí verás los mantenimientos que apuntes, con sus kilómetros."),
      h("p.ends", {}, h("span", {}, "Total gastado"), h("b", {}, euros(total(own)))),
      v.bought_on && quiet(`Desde que lo compraste: ${showDay(v.bought_on)}.`),
      link(address("/gastos", mine.length > 1 ? [code] : []), "Ver todos sus gastos"),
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
