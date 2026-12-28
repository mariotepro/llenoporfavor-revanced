// Screens where something is written: the forms of the expenses, and the photos.

import { catalog, groupOf, nameOf } from "./catalog.js";
import { isBefore, newCode, NOTHING } from "./copy.js";
import { arrow, h, icon, spoken } from "./dom.js";
import { dayBefore, show, showDay, showLongDay, today } from "./figures.js";
import { doubt, dueOf, expenseOf, literPrice, somethingUseful, toCheck, WORK_NAMES, written } from "./forms.js";
import { ask, big, bigInput, deletion, field, vehicleLine } from "./parts.js";
import { gallery, picker } from "./photos.js";
import { complain, suggestions, vehicleChange } from "./saving.js";
import { forgetPhotos, keepAnswer, keepDraft, keepPhoto } from "./store.js";
import { askClaude, openPhoto } from "./sync.js";

const WORKS = [
  "Cambio de ruedas",
  "Aceite y filtros",
  "Pastillas de freno",
  "Batería",
  "Correa de distribución",
  "Líquido de frenos",
  "Limpiaparabrisas",
];
const TYPING_MS = 300;
const DUE_FIELDS = { seguro: "insurance_due", itv: "inspection_due" };

const choices = (pairs, chosen) =>
  pairs.map(([value, name]) => h("option", { value, selected: value === chosen }, name));

// The kinds of expense, in the order and the groups in which they are chosen.
const USUAL = "repostaje";
export const KIND_GROUPS = {
  "En ruta": ["parking", "peaje", "multa"],
  Taller: ["mantenimiento", "reparacion", "neumaticos", "revision"],
  Papeles: ["seguro", "itv", "impuesto"],
  "Lo demás": ["compra", "otro"],
};

/* Expenses */

const FIELDS = {
  fuel: ["amount", "day", "units", "price", "km", "place", "note"],
  upkeep: ["amount", "day", "work", "km", "place", "note"],
  due: ["amount", "day", "due", "km", "place", "note"],
  other: ["amount", "day", "km", "place", "note"],
  unnamed: ["amount", "day", "work", "km", "place", "note"],
};
const PLAIN = ["units", "price", "due", "km", "place"];
// What is not asked at once. The odometer is, when it is useful for the history or for the consumption.
const SECOND = { fuel: ["price", "place", "note"], upkeep: ["place", "note"] };
const SECOND_TITLES = { fuel: "Precio del litro, sitio, nota y fotos", upkeep: "Sitio, nota y fotos" };

function amountField(value, isUpkeep) {
  return h(
    "label.ask.amount",
    {},
    h("b", {}, "Importe", spoken(" en €")),
    isUpkeep && h("small", {}, "Si no te ha costado nada, déjalo vacío."),
    bigInput({ name: "amount", value, inputmode: "decimal", required: !isUpkeep }, "€"),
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
    usual.forEach(({ day, button }) => button.setAttribute("aria-pressed", `${day === input.value}`));
    other.classList.toggle("on", Boolean(input.value) && !isUsual);
  };
  input.addEventListener("input", update);
  update();
  return h("div.ask.when", {}, h("b", {}, "Fecha"), text, h("div.pills", {}, usual.map(({ button }) => button), other));
}

function workField(value, kind) {
  const group = groupOf(kind);
  const isUpkeep = group === "upkeep";
  const input = { name: "work", value, maxlength: catalog.limits.short, required: !isUpkeep, list: isUpkeep && "works" };
  const hint = isUpkeep ? "Por ejemplo, cambio de ruedas" : "Por ejemplo, informe del vehículo";
  return [field(WORK_NAMES[group], input, { hint }), isUpkeep && suggestions("works", WORKS)];
}

function plainField(name, value, vehicle) {
  const decimal = { name, value, inputmode: "decimal" };
  switch (name) {
    case "units":
      return field("Litros (opcional)", decimal, { unit: "L" });
    case "price":
      return field("€ por litro (opcional)", decimal, { unit: "€" });
    case "km": {
      const hint = vehicle.last_km > 0 && `El último dato es ${show(vehicle.last_km)}`;
      return field("Kilómetros (opcional)", { name, value, inputmode: "numeric" }, { hint, unit: "km" });
    }
    case "due":
      return field("Vence el (opcional)", { name, value, type: "date" }, { hint: "Te avisaremos en el inicio." });
    default:
      return field("Sitio (opcional)", { name, value, maxlength: catalog.limits.short });
  }
}

function noteField(value, isUpkeep) {
  const attributes = { name: "note", rows: isUpkeep ? 5 : 3, maxlength: catalog.limits.long };
  return ask("Nota (opcional)", null, h("textarea", attributes, value));
}

// Draws some of the fields, always in the same order: first how much and when.
function drawFields(names, { fields, kind, vehicle }) {
  const has = (name) => names.includes(name);
  const isUpkeep = groupOf(kind) === "upkeep";
  return [
    has("amount") && amountField(fields.amount, isUpkeep),
    has("day") && dayField(fields.day),
    has("work") && workField(fields.work, kind),
    PLAIN.filter(has).map((name) => plainField(name, fields[name], vehicle)),
    has("note") && noteField(fields.note, isUpkeep),
  ];
}

const readAmount = (amount, kind) =>
  h("div.card.paid", {}, h("b", {}, nameOf(kind)), amount && big(`${amount}\u00a0€`));

// Lists what is already known, to read it and not to fill it in.
function summaryOf(fields, kind, rest) {
  const given = (name) => rest.includes(name) && fields[name];
  const day = (name) => given(name) && showDay(fields[name]);
  const lines = [
    ["Fecha", day("day")],
    ["Vence el", day("due")],
    [WORK_NAMES[groupOf(kind)], given("work")],
    ["Litros", given("units")],
    ["€ por litro", given("price") || (rest.includes("price") && literPrice(fields))],
    ["Kilómetros", given("km")],
    ["Sitio", given("place")],
    ["Nota", given("note")],
  ].filter(([, value]) => value);
  const line = (style, name, value) => h(style, {}, h("dt", {}, name), h("dd", {}, value));
  return h(
    "dl.lines.summary",
    {},
    lines.map(([name, value]) => line("div", name, value)),
    fields.is_full && groupOf(kind) === "fuel" && line("div.full", "Depósito", "Lleno"),
  );
}

const fullField = (isFull) =>
  h("label.tank", {}, "He llenado el depósito", h("input", { type: "checkbox", name: "is_full", checked: Boolean(isFull) }));

// Draws the fields of a kind. After reading photos, only those to look at are open and the rest are in a summary.
function expenseFields({ look, changeKind, attached, ...given }) {
  const { fields, kind } = given;
  const draw = (names) => drawFields(names, given);
  const all = FIELDS[groupOf(kind)];
  const full = groupOf(kind) === "fuel" && fullField(fields.is_full);
  if (!look) {
    const second = SECOND[groupOf(kind)] ?? ["km", "place", "note"];
    const title = SECOND_TITLES[groupOf(kind)] ?? "Kilómetros, sitio, nota y fotos";
    return [
      draw(all.filter((name) => !second.includes(name))),
      full && h("p.liter", { "aria-live": "polite" }),
      full,
      h("details.more", {}, h("summary.button.secondary", {}, title), h("div.fields", {}, draw(second), attached)),
    ];
  }
  const rest = all.filter((name) => !look.includes(name));
  const kinds = Object.entries(catalog.kinds).map(([key, [name]]) => [key, name]);
  const select = ask("Tipo de gasto", null, h("select", { name: "kind", change: changeKind }, choices(kinds, kind)));
  const isKindOpen = look.includes("kind");
  const isOpen = isKindOpen || rest.length < all.length;
  const isKnown = rest.some((name) => fields[name]);
  return [
    isKnown && readAmount(rest.includes("amount") && fields.amount, kind),
    isOpen &&
      h(
        "section.look",
        {},
        h("h2", {}, isKnown ? "Revisa esto" : "Rellena esto"),
        isKindOpen && select,
        draw(all.filter((name) => look.includes(name))),
      ),
    isKnown && summaryOf(fields, kind, rest),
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
  const { vehicle, others, record, fields, kind, look, problem: known = "", photos, ready, attached } = given;
  const { label, onSaved, onTyped = () => {}, style = "form" } = given;
  const problem = h("p.problem", { role: "alert", hidden: !known }, known);
  const button = h("button", {}, label);
  const inside = h("div.fields");
  let current = kind;
  let confirmed = "";
  const typed = () => Object.fromEntries(new FormData(form));
  // A checkbox that is off is not among what is typed.
  const now = () => ({ ...typed(), is_full: form.elements.is_full?.checked ?? true });
  const draw = (values, open) => {
    const changeKind = ({ target }) => {
      current = target.value;
      const values = now();
      problem.hidden = true;
      // The new kind has other fields, so they have to be seen before saving.
      draw(values, ["kind", ...toCheck(values, current, others).look]);
    };
    inside.replaceChildren(
      ...h("div", {}, expenseFields({ fields: values, kind: current, vehicle, look: open, changeKind, attached })).childNodes,
    );
  };
  const openRest = () => form.querySelector(".rest")?.setAttribute("open", "");
  const submit = async (event) => {
    event.preventDefault();
    try {
      const checked = { ...expenseOf(typed(), current), vehicle: vehicle.code };
      const due = dueOf(typed(), current);
      const strange = doubt(checked, others);
      if (strange && strange !== confirmed) {
        confirmed = strange;
        button.textContent = "Guardar así";
        problem.textContent = `${strange} Cámbialo, o guárdalo así si está bien.`;
        problem.hidden = false;
        openRest();
        return;
      }
      await ready?.();
      const value = { ...checked, photos: await keepNew(photos) };
      await onSaved(value, await actions.save([{ ...record, value }, ...dueChange(vehicle, current, due)]));
    } catch (error) {
      complain(error, form);
    }
  };
  // The kind is only known after "change".
  const tell = () => {
    const liter = literPrice(typed());
    form.querySelector(".liter")?.replaceChildren(liter && `Sale a ${liter}\u00a0€ el litro.`);
    onTyped({ ...now(), kind: current });
  };
  const about = { submit, input: tell, change: tell, novalidate: true };
  const form = h(style, about, inside, look && attached, h("div.foot", {}, problem, button));
  draw(fields, look);
  return form;
}

// Part of the form where the photos of an expense are seen, added and removed.
function photoFields(codes = []) {
  const saved = codes.map((code) => ({ code, blob: openPhoto(code) }));
  const { photos, ready, fields } = picker({ saved });
  return { photos, ready, saved, attached: h("fieldset", {}, h("legend", {}, "Fotos"), fields) };
}

const expensesOf = (expenses, vehicle, except) =>
  expenses.filter((e) => e.vehicle === vehicle.code && e.code !== except);

function newExpenseForm({ vehicle, expenses, actions, draft, ...rest }) {
  const others = expensesOf(expenses, vehicle);
  const onSaved = async (value, undo) => {
    await forgetPhotos(rest.record.code);
    const told = isBefore(value, vehicle) ? "No suma, porque es de antes de tu compra." : somethingUseful(value, others);
    const undoAll = async () => {
      // First, so that the photos are never missing.
      if (draft) {
        await keepDraft(draft);
      }
      await undo();
    };
    await actions.go("/gastos", ["Gasto guardado.", told].filter(Boolean).join(" "), undoAll);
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
    isLost: true,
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
  const remove = async () => {
    try {
      await actions.save([{ ...record, value: null }]);
      await actions.go("/gastos", "Gasto borrado.");
    } catch (error) {
      complain(error);
    }
  };
  const onSaved = (value, undo) => {
    // A photo that has been removed may be nowhere by the time it is wanted back.
    const hasAll = (saved.photos ?? []).every((photo) => value.photos.includes(photo));
    return actions.go("/gastos", "Cambios guardados.", hasAll && undo);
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
    onSaved,
  };
  return {
    title: nameOf(saved.kind),
    back: "/gastos",
    tab: "/gastos",
    isForm: true,
    isLost: true,
    body: [
      vehicleLine(vehicle),
      attached.saved.length > 0 && gallery(attached.saved.map(({ blob }) => blob)),
      expenseForm(form, actions),
      deletion("Borrar gasto", saved.photos?.length ? "Se borrarán este gasto y sus fotos." : "Se borrará este gasto.", remove),
    ],
  };
}

/* Photos */

function photoForm(vehicle, actions) {
  const start = async (photos) => {
    const id = newCode();
    try {
      await keepDraft({ id, vehicle: vehicle.code, name: vehicle.name, photos: photos.map(({ blob }) => blob) });
      await actions.go(`/revisar/${id}`);
    } catch (error) {
      complain(error);
    }
  };
  const hint = "Del ticket o la factura. Rellenamos los datos y tú los confirmas.";
  return h(
    "div.card.first",
    {},
    h("h2", {}, "Con una foto"),
    h("p", {}, hint),
    picker({ onChange: start }).fields,
  );
}

export function chooseKind({ vehicles, params: [code], actions }) {
  const vehicle = vehicles.find((v) => v.code === code);
  if (!vehicle) {
    return null;
  }
  const noPhotos = "Todavía no podemos leer fotos. De momento, apunta el gasto a mano.";
  const tile = (style, kind, ...more) =>
    h(style, { href: `/apuntar/${code}/${kind}` }, icon(kind), h("b.name", {}, nameOf(kind)), more);
  const group = ([name, kinds]) => [
    h("h3", {}, name),
    h(kinds.length % 3 ? "div.tiles.three.two" : "div.tiles.three", {}, kinds.map((kind) => tile("a.card", kind))),
  ];
  return {
    title: "¿Qué quieres apuntar?",
    back: "/apuntar",
    close: "/",
    isForm: true,
    body: [
      vehicleLine(vehicle),
      catalog.reads ? photoForm(vehicle, actions) : h("div.card", {}, h("h2", {}, "Con fotos"), h("p", {}, noPhotos)),
      h("section", {}, h("h2", {}, "A mano"), tile("a.card.main", USUAL, arrow()), Object.entries(KIND_GROUPS).map(group)),
    ],
  };
}

// What happens in this visit with the photos of each draft: "reading" or "unsent".
const readings = new Map();

async function read(draft, vehicle, actions) {
  readings.set(draft.id, "reading");
  actions.learn(draft.id);
  try {
    const answer = await askClaude(draft.photos, vehicle);
    await keepAnswer(draft.id, answer);
    readings.delete(draft.id);
  } catch (error) {
    console.warn("The photos were not read", error);
    readings.set(draft.id, "unsent");
  }
  actions.learn(draft.id);
}

// Does something after a touch, and says so if this phone could not keep it.
const attempt = (action) => async (event) => {
  event.preventDefault();
  try {
    await action();
  } catch (error) {
    complain(error);
  }
};

// Lets the person add and remove photos of a draft, which is kept each time.
function draftPhotos(draft, onChange) {
  const saved = draft.photos.map((blob, index) => ({ code: `${draft.id}-${index}`, blob, isNew: true }));
  let kept = Promise.resolve();
  // Without photos nor data there is nothing to go on with.
  const save = () => (draft.photos.length || draft.answer ? keepDraft(draft) : forgetPhotos(draft.id));
  const keep = (photos) => {
    draft.photos = photos.map(({ blob }) => blob);
    onChange();
    // It has to be tried again even if the previous one failed.
    kept = kept.then(save, save);
    kept.catch((error) => complain(error));
  };
  const { photos, ready, fields } = picker({ saved, onChange: keep });
  const settled = async () => {
    await ready();
    // There may be room by now.
    await kept.catch(save);
  };
  return { photos, ready: settled, fields };
}

function unreadDraft(draft, vehicle, actions) {
  const button = h("button");
  const count = () => {
    const { length } = draft.photos;
    button.textContent = length === 1 ? "Leer la foto" : `Leer las ${length} fotos`;
    button.hidden = !catalog.reads || length === 0;
    byHand.hidden = length === 0;
  };
  const submit = attempt(async () => {
    await ready();
    void read(draft, vehicle, actions);
  });
  const fill = attempt(async () => {
    await ready();
    await keepAnswer(draft.id, { values: {}, problem: "" });
    readings.delete(draft.id);
    await actions.refresh();
  });
  const byHand = h("button.secondary", { type: "button", click: fill }, "Rellenar a mano");
  const { ready, fields } = draftPhotos(draft, count);
  count();
  return h(
    "form.draft",
    { submit },
    h(
      "div.fields",
      {},
      fields,
      h("small", {}, `Puedes añadir el surtidor y el cuentakilómetros, hasta ${catalog.photos} fotos.`),
    ),
    h(
      "div.foot",
      {},
      catalog.reads && h("small", {}, "Para leerlas, se envían a Anthropic, la empresa de Claude. Después se guardan con el gasto."),
      button,
      byHand,
    ),
  );
}

function readDraft(draft, vehicle, { expenses, actions }) {
  const { problem } = draft.answer;
  const values = { ...draft.answer.values };
  const isUndated = !values.day;
  if (isUndated) {
    // An expense is usually added on its day, even if it is finished later.
    values.day = today(new Date(draft.at));
    values.doubtful = [...(values.doubtful ?? []), "day"];
  }
  // No photo shows whether the tank was filled, and it is the usual.
  const fields = { is_full: true, ...values };
  const kind = values.kind ?? "repostaje";
  const checked = toCheck(fields, kind, expensesOf(expenses, vehicle));
  const record = { type: "expense", code: draft.id, seen: NOTHING };
  const look = values.kind ? checked.look : ["kind", ...checked.look];
  const unseen = isUndated && values.kind ? "No vemos la fecha en las fotos. Comprueba la que hemos puesto." : "";
  let timer = 0;
  const readAgain = attempt(async () => {
    await ready();
    clearTimeout(timer);
    void read(draft, vehicle, actions);
  });
  const again = h("button.secondary", { type: "button", click: readAgain }, "Leer las fotos otra vez");
  const update = () => {
    again.hidden = !catalog.reads || draft.photos.length === 0;
  };
  const { photos, ready, fields: photoList } = draftPhotos(draft, update);
  update();
  const onTyped = (typed) => {
    draft.answer = { values: { ...values, ...typed }, problem: "" };
    clearTimeout(timer);
    timer = setTimeout(() => {
      keepAnswer(draft.id, draft.answer).catch((error) => console.warn("Draft not kept", error));
    }, TYPING_MS);
  };
  return [
    gallery(draft.photos),
    h(
      "details.retake",
      {},
      h("summary.button.secondary", {}, "Añadir o quitar fotos"),
      h("div.fields", {}, photoList, again, h("small", {}, "Si las lees otra vez, cambiaremos los datos de abajo por lo que pongan.")),
    ),
    newExpenseForm({
      vehicle,
      expenses,
      actions,
      draft,
      record,
      fields,
      kind,
      look,
      photos,
      ready,
      onTyped,
      problem: problem ?? (unseen || checked.problem),
    }),
  ];
}

export function review(context) {
  const { vehicles, drafts, params, actions } = context;
  const draft = drafts.find((one) => one.id === params[0]);
  const vehicle = vehicles.find((v) => v.code === draft?.vehicle);
  if (!vehicle) {
    return null;
  }
  const page = { back: "/", close: "/", isForm: true };
  const unsent = "No hemos podido leer las fotos. Están guardadas en este móvil: prueba otra vez cuando haya cobertura.";
  const line = [vehicleLine(vehicle), readings.get(draft.id) === "unsent" && h("p.card", { role: "status" }, unsent)];
  if (readings.get(draft.id) === "reading") {
    return { ...page, title: "Leyendo", body: [line, gallery(draft.photos), h("p", { role: "status" }, "Leyendo las fotos…")] };
  }
  if (draft.answer) {
    return { ...page, title: draft.answer.values?.amount ? "¿Está bien?" : "Revisar gasto", body: [line, readDraft(draft, vehicle, context)] };
  }
  return { ...page, title: "Fotos del gasto", body: [line, unreadDraft(draft, vehicle, actions)] };
}
