// Screens where something is written: the forms of the expenses, and the photos.

import { catalog, groupOf, nameOf } from "./catalog.js";
import { isBefore, newCode, NOTHING } from "./copy.js";
import { h, icon, spoken } from "./dom.js";
import { dayBefore, show, showDay, showLongDay, today } from "./figures.js";
import { doubt, dueOf, expenseOf, Mistake, somethingUseful, toCheck, WORK_NAMES, written } from "./forms.js";
import { big, bigInput, deletion, row, vehicleLine } from "./parts.js";
import { gallery, picker } from "./photos.js";
import { complain, problemLine, suggestions, vehicleChange } from "./saving.js";
import { forgetPhotos, keepPhoto, keepPhotos } from "./store.js";
import { askClaude, connection, openPhoto } from "./sync.js";

const WORKS = [
  "Cambio de ruedas",
  "Aceite y filtros",
  "Pastillas de freno",
  "Batería",
  "Correa de distribución",
  "Líquido de frenos",
  "Limpiaparabrisas",
];
const DUE_FIELDS = { seguro: "insurance_due", itv: "inspection_due" };

const choices = (pairs, chosen) =>
  pairs.map(([value, name]) => h("option", { value, selected: value === chosen }, name));

/* Expenses */

const FIELDS = {
  fuel: ["amount", "day", "units", "price", "km", "place", "note"],
  upkeep: ["amount", "day", "work", "km", "place", "note"],
  due: ["amount", "day", "due", "km", "place", "note"],
  other: ["amount", "day", "km", "place", "note"],
  unnamed: ["amount", "day", "work", "km", "place", "note"],
};
const IN_ROWS = ["units", "price", "due", "km", "place"];
// The odometer is only asked at once when it is useful for the history or for the consumption.
const secondOf = (kind) => (["fuel", "upkeep"].includes(groupOf(kind)) ? ["place", "note"] : ["km", "place", "note"]);

function amountField(value, isUpkeep) {
  const attributes = { name: "amount", value, inputmode: "decimal", placeholder: "0,00", required: !isUpkeep };
  return h(
    "label.amount",
    {},
    spoken("Importe en €"),
    bigInput(attributes, "€"),
    isUpkeep && h("small", {}, "Si no te ha costado nada, déjalo vacío."),
  );
}

// The two usual days take one tap, and the calendar is under the third button.
function dayField(value) {
  const text = h("p.day");
  const input = h("input", { type: "date", name: "day", value, max: today(), required: true, "aria-label": "Fecha" });
  const usual = [
    ["Hoy", today()],
    ["Ayer", dayBefore(today())],
  ].map(([name, day]) => {
    const click = () => {
      input.value = day;
      // So that the app knows that something has changed.
      input.dispatchEvent(new Event("input", { bubbles: true }));
    };
    return { day, button: h("button.pill", { type: "button", click }, name) };
  });
  const other = h("label.pill", {}, "Otro día", input);
  const update = () => {
    const isUsual = usual.some(({ day }) => day === input.value);
    text.textContent = input.value ? showLongDay(input.value) : "Elige la fecha";
    text.classList.toggle("urgent", !input.value);
    usual.forEach(({ day, button }) => button.setAttribute("aria-pressed", `${day === input.value}`));
    other.classList.toggle("on", Boolean(input.value) && !isUsual);
  };
  input.addEventListener("input", update);
  update();
  return h("div.when", {}, text, h("div.pills", {}, usual.map(({ button }) => button), other));
}

function workField(value, kind) {
  const group = groupOf(kind);
  const isUpkeep = group === "upkeep";
  const hint = isUpkeep ? { list: "works", placeholder: "Cambio de ruedas" } : { placeholder: "Informe del vehículo" };
  const input = h("input", { name: "work", value, maxlength: catalog.limits.short, required: !isUpkeep, ...hint });
  return h("label.title", {}, WORK_NAMES[group], input, isUpkeep && suggestions("works", WORKS));
}

function rowField(name, value, vehicle) {
  const decimal = { name, value, inputmode: "decimal" };
  switch (name) {
    case "units":
      return row("Litros", { ...decimal, placeholder: "0,00" });
    case "price":
      return row("€ por litro", { ...decimal, placeholder: "0,000" });
    case "km": {
      const last = vehicle.last_km > 0 && `Los últimos: ${show(vehicle.last_km)}`;
      return row("Kilómetros", { name, value, inputmode: "numeric", placeholder: "0" }, last);
    }
    case "due":
      return row("Vence el", { name, value, type: "date" }, "Te avisaremos en el inicio.");
    default:
      return row("Sitio", { name, value, maxlength: catalog.limits.short, placeholder: "Dónde ha sido" });
  }
}

function noteField(value, isUpkeep) {
  const attributes = { name: "note", rows: isUpkeep ? 5 : 3, maxlength: catalog.limits.long };
  return h("label", {}, "Nota", h("textarea", attributes, value));
}

// Draws some of the fields, always in the same order: first how much and when.
function drawFields(names, { fields, kind, vehicle }) {
  const has = (name) => names.includes(name);
  const isUpkeep = groupOf(kind) === "upkeep";
  const rows = IN_ROWS.filter(has).map((name) => rowField(name, fields[name], vehicle));
  return [
    has("amount") && amountField(fields.amount, isUpkeep),
    has("day") && dayField(fields.day),
    has("work") && workField(fields.work, kind),
    rows.length > 0 && h("div.rows", {}, rows),
    has("note") && noteField(fields.note, isUpkeep),
  ];
}

function summaryOf(fields, kind, rest) {
  const has = (name) => rest.includes(name) && fields[name];
  const place = has("place") ? ` · ${fields.place}` : "";
  return h(
    "div.card.summary",
    {},
    h("b", {}, nameOf(kind)),
    has("amount") && big(`${fields.amount}\u00a0€`),
    fields.is_full && h("p.full", {}, "Depósito lleno"),
    has("units") && has("price") && h("p", {}, `${fields.units} litros a ${fields.price}\u00a0€`),
    has("work") && h("p", {}, fields.work),
    has("note") && h("p.note", {}, fields.note),
    has("km") && h("p", {}, `${fields.km} km`),
    has("day") && h("p", {}, `${showDay(fields.day)}${place}`),
    has("due") && h("p", {}, `Vence el ${showDay(fields.due)}`),
  );
}

const fullField = (isFull) =>
  h(
    "div.rows.tank",
    {},
    h(
      "label",
      {},
      h("span", {}, "He llenado el depósito"),
      h("input", { type: "checkbox", name: "is_full", checked: Boolean(isFull) }),
    ),
  );

// Draws the fields of a kind. After reading photos, only those to look at are open and the rest are in a summary.
function expenseFields({ look, changeKind, ...given }) {
  const { fields, kind } = given;
  const draw = (names) => drawFields(names, given);
  const all = FIELDS[groupOf(kind)];
  const full = groupOf(kind) === "fuel" && fullField(fields.is_full);
  if (!look) {
    const second = secondOf(kind);
    const title = second.includes("km") ? "Kilómetros, sitio y nota" : "Sitio y nota";
    return [
      draw(all.filter((name) => !second.includes(name))),
      full,
      h("details.more", {}, h("summary.button.secondary", {}, title), h("div.fields", {}, draw(second))),
    ];
  }
  const rest = all.filter((name) => !look.includes(name));
  const kinds = Object.entries(catalog.kinds).map(([key, [name]]) => [key, name]);
  const select = h("label", {}, "Tipo de gasto", h("select", { name: "kind", change: changeKind }, choices(kinds, kind)));
  const isKindOpen = look.includes("kind");
  const isOpen = isKindOpen || rest.length < all.length;
  return [
    summaryOf(fields, kind, rest),
    isOpen && h("h2", {}, "Revisa esto"),
    isKindOpen && select,
    draw(all.filter((name) => look.includes(name))),
    full,
    h(
      "details.rest",
      {},
      h("summary.button.secondary", {}, isOpen ? "Cambiar otros datos" : "Cambiar algo"),
      h("div.fields", {}, !isKindOpen && select, draw(rest)),
    ),
  ];
}

// Returns the change of the vehicle when its insurance or its inspection ends later than what was known.
function dueChange(vehicle, kind, due) {
  const field = DUE_FIELDS[kind];
  const isLater = due && due > (vehicle[field] ?? "");
  return isLater ? [vehicleChange(vehicle, { [field]: due })] : [];
}

async function keepNew(photos) {
  await Promise.all(photos.filter((photo) => photo.isNew).map(({ code, blob }) => keepPhoto(code, blob)));
  return photos.map(({ code }) => code);
}

function expenseForm(given, actions) {
  const { vehicle, others, record, fields, kind, look, problem: known, photos, ready, attached } = given;
  const { label, onSaved, style = "form" } = given;
  const problem = problemLine(known);
  const button = h("button", {}, label);
  const inside = h("div.fields");
  let current = kind;
  let confirmed = "";
  const typed = () => Object.fromEntries(new FormData(form));
  const draw = (values, open) => {
    const changeKind = ({ target }) => {
      current = target.value;
      const now = { ...typed(), is_full: form.elements.is_full?.checked ?? true };
      problem.hidden = true;
      // The new kind has other fields, so they have to be seen before saving.
      draw(now, ["kind", ...toCheck(now, current, others).look]);
    };
    inside.replaceChildren(
      ...h("div", {}, expenseFields({ fields: values, kind: current, vehicle, look: open, changeKind })).childNodes,
    );
  };
  const submit = async (event) => {
    event.preventDefault();
    try {
      const checked = { ...expenseOf(typed(), current), vehicle: vehicle.code };
      const due = dueOf(typed(), current);
      const strange = doubt(checked, others);
      if (strange && strange !== confirmed) {
        confirmed = strange;
        button.textContent = "Guardar así";
        throw new Mistake(`${strange} Cámbialo, o guárdalo así si está bien.`);
      }
      await ready?.();
      const value = { ...checked, photos: await keepNew(photos) };
      await actions.save([{ ...record, value }, ...dueChange(vehicle, current, due)]);
      await onSaved(value);
    } catch (error) {
      form.querySelector(".rest")?.setAttribute("open", "");
      complain(problem, error);
    }
  };
  const form = h(style, { submit }, inside, attached, problem, h("div.foot", {}, button));
  draw(fields, look);
  return form;
}

// Part of the form where the photos of an expense are seen, added and removed.
function photoFields(codes = []) {
  const saved = codes.map((code) => ({ code, blob: openPhoto(code) }));
  const { photos, ready, fields } = picker({ saved, button: "label.button.secondary" });
  return { photos, ready, saved, attached: h("fieldset", {}, h("legend", {}, "Fotos"), fields) };
}

const expensesOf = (expenses, vehicle, except) =>
  expenses.filter((e) => e.vehicle === vehicle.code && e.code !== except);

function newExpenseForm({ vehicle, expenses, actions, ...rest }) {
  const others = expensesOf(expenses, vehicle);
  const onSaved = async (value) => {
    await forgetPhotos(rest.record.code);
    const told = isBefore(value, vehicle) ? "No suma, porque es de antes de tu compra." : somethingUseful(value, others);
    await actions.go("/gastos", ["Gasto guardado.", told].filter(Boolean).join(" "));
  };
  return expenseForm({ ...rest, vehicle, others, onSaved, label: "Guardar gasto" }, actions);
}

export function newExpense({ vehicles, expenses, params: [vehicleCode, kind], actions }) {
  const vehicle = vehicles.find((v) => v.code === vehicleCode);
  if (!vehicle || !Object.hasOwn(catalog.kinds, kind)) {
    return null;
  }
  const record = { type: "expense", code: newCode(), seen: NOTHING };
  const fields = { day: today(), is_full: true };
  return {
    title: nameOf(kind),
    back: `/apuntar/${vehicle.code}`,
    close: "/",
    isForm: true,
    body: [vehicleLine(vehicle), newExpenseForm({ vehicle, expenses, actions, record, fields, kind, ...photoFields() })],
  };
}

export function editExpense({ vehicles, expenses, params: [code], actions }) {
  const saved = expenses.find((e) => e.code === code);
  if (!saved) {
    return null;
  }
  const vehicle = vehicles.find((v) => v.code === saved.vehicle);
  const record = { type: "expense", code, seen: saved.version };
  const problem = problemLine();
  const remove = async () => {
    try {
      await actions.save([{ ...record, value: null }]);
      actions.go("/gastos", "Gasto borrado.");
    } catch (error) {
      complain(problem, error);
    }
  };
  const attached = photoFields(saved.photos);
  const form = {
    vehicle,
    others: expensesOf(expenses, vehicle, code),
    record,
    fields: written(saved),
    kind: saved.kind,
    look: [],
    style: "form.seen",
    ...attached,
    label: "Guardar cambios",
    onSaved: () => actions.go("/gastos", "Cambios guardados."),
  };
  return {
    title: nameOf(saved.kind),
    back: "/gastos",
    isForm: true,
    body: [
      vehicleLine(vehicle),
      attached.saved.length > 0 && gallery(attached.saved.map(({ blob }) => blob)),
      expenseForm(form, actions),
      deletion("Borrar gasto", saved.photos?.length ? "Se borrarán este gasto y sus fotos." : "Se borrará este gasto.", remove),
      problem,
    ],
  };
}

/* Photos */

function photoForm(vehicle, actions) {
  const button = h("button", { hidden: true }, "Leer las fotos");
  const problem = problemLine();
  const onChange = (chosen) => {
    button.hidden = chosen.length === 0;
  };
  const { photos, ready, fields } = picker({ onChange });
  const submit = async (event) => {
    event.preventDefault();
    const id = newCode();
    try {
      await ready();
      await keepPhotos({ id, vehicle: vehicle.code, name: vehicle.name, photos: photos.map(({ blob }) => blob) });
      actions.go(`/revisar/${id}`);
    } catch (error) {
      complain(problem, error);
    }
  };
  const hint = `Haz una foto del ticket o la factura. Puedes añadir el surtidor y el cuentakilómetros, hasta ${catalog.photos} fotos.`;
  return h(
    "form.card",
    { submit },
    h("div.main", {}, icon("camera"), h("span", {}, h("h2.name", {}, "Con una foto"), h("small", {}, hint))),
    fields,
    button,
    problem,
    h("small", {}, "Las fotos se envían a Anthropic, la empresa de Claude, para leerlas. Después se guardan con el gasto."),
  );
}

export function chooseKind({ vehicles, params: [code], actions }) {
  const vehicle = vehicles.find((v) => v.code === code);
  if (!vehicle) {
    return null;
  }
  const noPhotos = "Todavía no podemos leer fotos. De momento, apunta el gasto a mano.";
  const kinds = Object.keys(catalog.kinds);
  const usual = kinds.find((kind) => groupOf(kind) === "fuel");
  const others = kinds.filter((kind) => kind !== usual);
  const tile = (style, kind) =>
    h(style, { href: `/apuntar/${code}/${kind}` }, icon(kind), h("b.name", {}, nameOf(kind)));
  return {
    title: "¿Qué quieres apuntar?",
    back: "/apuntar",
    close: "/",
    isForm: true,
    body: [
      vehicleLine(vehicle),
      catalog.reads ? photoForm(vehicle, actions) : h("div.card", {}, h("h2", {}, "Con fotos"), h("p", {}, noPhotos)),
      h("h2", {}, "A mano"),
      tile("a.card.main", usual),
      h("div.tiles.three", {}, others.map((kind) => tile("a.card", kind))),
    ],
  };
}

// Answers of this visit, by the photos they come from. "undefined" is that nobody has asked yet.
const answers = new Map();

async function read(item, vehicle, actions) {
  answers.set(item.id, "reading");
  try {
    answers.set(item.id, await askClaude(item.photos, vehicle));
  } catch (error) {
    console.warn("The photos were not sent", error);
    answers.set(item.id, "unsent");
  }
  actions.refresh();
}

function reviewForm(item, vehicle, { values, problem }, { expenses, actions }) {
  // No photo shows whether the tank was filled, and it is the usual.
  const fields = { is_full: true, ...values };
  const kind = values?.kind ?? "repostaje";
  const checked = toCheck(fields, kind, expensesOf(expenses, vehicle));
  const record = { type: "expense", code: item.id, seen: NOTHING };
  const look = problem ? ["kind", ...checked.look] : checked.look;
  return newExpenseForm({
    vehicle,
    expenses,
    actions,
    record,
    fields,
    kind,
    look,
    photos: item.photos.map((blob, index) => ({ code: `${item.id}-${index}`, blob, isNew: true })),
    problem: problem ?? checked.problem,
  });
}

export function review(context) {
  const { vehicles, photos, params, actions } = context;
  const item = photos.find((one) => one.id === params[0]);
  const vehicle = vehicles.find((v) => v.code === item?.vehicle);
  if (!vehicle) {
    return null;
  }
  const answer = answers.get(item.id);
  if (!answer && connection.isReachable) {
    void read(item, vehicle, actions);
  }
  const isRead = typeof answer === "object";
  const retry = () => {
    void read(item, vehicle, actions);
    // The button goes away, so that the photos are not sent twice.
    void actions.refresh();
  };
  const waiting = [
    h("p", {}, "Las fotos están guardadas en este móvil. Las leeremos cuando haya cobertura."),
    h("button", { type: "button", click: retry }, "Probar otra vez"),
  ];
  const isWaiting = answer === "unsent" || (!answer && !connection.isReachable);
  const unread = isWaiting ? waiting : h("p", { role: "status" }, "Leyendo las fotos…");
  return {
    title: isRead ? "¿Está bien?" : "Fotos guardadas",
    back: "/",
    close: "/",
    isForm: isRead,
    body: [
      vehicleLine(vehicle),
      gallery(item.photos),
      isRead ? reviewForm(item, vehicle, answer, context) : unread,
    ],
  };
}
