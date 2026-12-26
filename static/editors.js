// Screens where something is written: the forms of the expenses, and the photos.

import { catalog, groupOf, nameOf } from "./catalog.js";
import { isBefore, newCode, NOTHING } from "./copy.js";
import { h, icon, spoken } from "./dom.js";
import { dayBefore, show, showDay, showLongDay, today } from "./figures.js";
import { doubt, dueOf, expenseOf, Mistake, somethingUseful, toCheck, WORK_NAMES, written } from "./forms.js";
import { big, bigInput, deletion, row, vehicleLine } from "./parts.js";
import { gallery, picker } from "./photos.js";
import { complain, problemLine, suggestions, vehicleChange } from "./saving.js";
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
  const isKnown = rest.some((name) => fields[name]);
  return [
    isKnown && summaryOf(fields, kind, rest),
    isOpen && h("h2", {}, isKnown ? "Revisa esto" : "Rellena esto"),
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
  const { label, onSaved, onTyped = () => {}, style = "form" } = given;
  const problem = problemLine(known);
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
  // The kind is only known after "change".
  const tell = () => onTyped({ ...now(), kind: current });
  const form = h(style, { submit, input: tell, change: tell }, inside, attached, problem, h("div.foot", {}, button));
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
  const problem = problemLine();
  const start = async (photos) => {
    const id = newCode();
    try {
      await keepDraft({ id, vehicle: vehicle.code, name: vehicle.name, photos: photos.map(({ blob }) => blob) });
      await actions.go(`/revisar/${id}`);
    } catch (error) {
      complain(problem, error);
    }
  };
  const hint = "Haz una foto del ticket o la factura. Después podrás añadir más.";
  return h(
    "div.card.first",
    {},
    h("div.main", {}, icon("camera"), h("span", {}, h("h2.name", {}, "Con una foto"), h("small", {}, hint))),
    picker({ onChange: start }).fields,
    problem,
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
const attempt = (problem, action) => async (event) => {
  event.preventDefault();
  try {
    await action();
  } catch (error) {
    complain(problem, error);
  }
};

// Lets the person add and remove photos of a draft, which is kept each time.
function draftPhotos(draft, problem, onChange) {
  const saved = draft.photos.map((blob, index) => ({ code: `${draft.id}-${index}`, blob, isNew: true }));
  let kept = Promise.resolve();
  // Without photos nor data there is nothing to go on with.
  const save = () => (draft.photos.length || draft.answer ? keepDraft(draft) : forgetPhotos(draft.id));
  const keep = (photos) => {
    draft.photos = photos.map(({ blob }) => blob);
    onChange();
    // It has to be tried again even if the previous one failed.
    kept = kept.then(save, save);
    kept.catch((error) => complain(problem, error));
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
  const problem = problemLine();
  const button = h("button");
  const count = () => {
    const { length } = draft.photos;
    button.textContent = length === 1 ? "Leer la foto" : `Leer las ${length} fotos`;
    button.hidden = !catalog.reads || length === 0;
    byHand.hidden = length === 0;
  };
  const submit = attempt(problem, async () => {
    await ready();
    void read(draft, vehicle, actions);
  });
  const fill = attempt(problem, async () => {
    await ready();
    await keepAnswer(draft.id, { values: {}, problem: "" });
    readings.delete(draft.id);
    await actions.refresh();
  });
  const byHand = h("button.secondary", { type: "button", click: fill }, "Rellenar a mano");
  const { ready, fields } = draftPhotos(draft, problem, count);
  count();
  return h(
    "form.draft",
    { submit },
    h(
      "div.fields",
      {},
      fields,
      h("small", {}, `Puedes añadir el surtidor y el cuentakilómetros, hasta ${catalog.photos} fotos.`),
      problem,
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
  const photoProblem = problemLine();
  let timer = 0;
  const readAgain = attempt(photoProblem, async () => {
    await ready();
    clearTimeout(timer);
    void read(draft, vehicle, actions);
  });
  const again = h("button.secondary", { type: "button", click: readAgain }, "Leer las fotos otra vez");
  const update = () => {
    again.hidden = !catalog.reads || draft.photos.length === 0;
  };
  const { photos, ready, fields: photoList } = draftPhotos(draft, photoProblem, update);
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
      h("div.fields", {}, photoList, photoProblem, again, h("small", {}, "Si las lees otra vez, cambiaremos los datos de abajo por lo que pongan.")),
    ),
    newExpenseForm({
      vehicle,
      expenses,
      actions,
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
