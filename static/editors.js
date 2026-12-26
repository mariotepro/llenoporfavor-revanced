// Screens where something is written: the forms of the vehicles and the expenses, and the photos.

import { catalog, groupOf, nameOf } from "./catalog.js";
import { isBefore, newCode, NOTHING } from "./copy.js";
import { h, icon } from "./dom.js";
import { show, showDay, today } from "./figures.js";
import { doubt, dueOf, expenseOf, Mistake, somethingUseful, toCheck, vehicleOf, written } from "./forms.js";
import { big, deletion, vehicleLine } from "./parts.js";
import { gallery, picker } from "./photos.js";
import { forgetPhotos, keepPhoto, keepPhotos } from "./store.js";
import { askClaude, connection, openPhoto } from "./sync.js";

const EMPTY_PARTS = 3;
const NOT_KEPT = "No hemos podido guardarlo en este móvil. Libera espacio y prueba otra vez.";
const WORKS = [
  "Cambio de ruedas",
  "Aceite y filtros",
  "Pastillas de freno",
  "Batería",
  "Correa de distribución",
  "Líquido de frenos",
  "Limpiaparabrisas",
];
const PARTS = [
  "Aceite",
  "Bombilla de cruce",
  "Bombilla de posición",
  "Neumáticos",
  "Presión",
  "Batería",
  "Filtro de aceite",
  "Pastillas de freno",
];
const DUE_FIELDS = { seguro: "insurance_due", itv: "inspection_due" };

const problemLine = (text = "") => h("p.problem", { role: "alert", hidden: !text }, text);
const suggestions = (id, options) => h("datalist", { id }, options.map((option) => h("option", {}, option)));
const choices = (pairs, chosen) =>
  pairs.map(([value, name]) => h("option", { value, selected: value === chosen }, name));

function complain(line, error) {
  if (!(error instanceof Mistake)) {
    console.warn("Not saved in this phone", error);
  }
  line.textContent = error instanceof Mistake ? error.message : NOT_KEPT;
  line.hidden = false;
  line.scrollIntoView({ block: "center" });
}

/* Vehicles */

const EMPTY_VEHICLE = {
  name: "",
  icon: "utilitario",
  color: "rojo",
  plate: "",
  fuel: "Gasolina",
  km: null,
  bought_on: null,
  inspection_due: null,
  insurance_due: null,
  insurer: "",
  policy: "",
  parts: [],
  notes: "",
};

function partFields([part, detail], index) {
  const maxlength = catalog.limits.short;
  const name = { name: "part", value: part, maxlength, list: "known", placeholder: "Aceite" };
  const value = { name: "detail", value: detail, maxlength, placeholder: "5W-30", autocomplete: "off" };
  return h(
    "div.pair",
    {},
    h("input", { ...name, "aria-label": `Dato ${index + 1}` }),
    h("input", { ...value, "aria-label": `Valor ${index + 1}` }),
  );
}

function iconChoice([key, name], chosen) {
  const input = h("input", { type: "radio", name: "icon", value: key, checked: key === chosen });
  return h("label", {}, input, icon(key), h("small", {}, name));
}

function vehicleFields(v) {
  const { limits } = catalog;
  const field = (label, attributes, ...more) =>
    h("label", {}, label, h("input", { autocomplete: "off", ...attributes }), more);
  const free = Math.min(EMPTY_PARTS, limits.parts - v.parts.length);
  const parts = [...v.parts, ...Array.from({ length: free }, () => ["", ""])];
  const colors = Object.entries(catalog.colors).map(([key, [name]]) => [key, name]);
  const fuels = catalog.fuels.map((fuel) => [fuel, fuel]);
  return [
    field("Nombre", {
      name: "name",
      value: v.name,
      maxlength: limits.name,
      placeholder: "Por ejemplo, Passat",
      required: true,
    }),
    h(
      "fieldset",
      {},
      h("legend", {}, "Tipo"),
      h("div.icons", {}, Object.entries(catalog.vehicles).map((one) => iconChoice(one, v.icon))),
    ),
    h("label", {}, "Color del dibujo", h("select", { name: "color" }, choices(colors, v.color))),
    h(
      "div.pair",
      {},
      field("Matrícula", { name: "plate", value: v.plate, maxlength: limits.plate, autocapitalize: "characters" }),
      h("label", {}, "Combustible", h("select", { name: "fuel" }, choices(fuels, v.fuel))),
    ),
    field(
      "Kilómetros",
      { name: "km", value: v.km === null ? "" : show(v.km), inputmode: "numeric" },
      h("small", {}, "Después se ponen al día con cada gasto."),
    ),
    field(
      "Lo compraste el",
      { type: "date", name: "bought_on", value: v.bought_on },
      h("small", {}, "Los gastos de antes se guardan, pero no suman. Si no pones fecha, suman todos."),
    ),
    h(
      "div.pair",
      {},
      field("El seguro vence el", { type: "date", name: "insurance_due", value: v.insurance_due }),
      field("La ITV vence el", { type: "date", name: "inspection_due", value: v.inspection_due }),
      field("Aseguradora", { name: "insurer", value: v.insurer, maxlength: limits.short }),
      field("Póliza", { name: "policy", value: v.policy, maxlength: limits.short }),
    ),
    h(
      "fieldset",
      {},
      h("legend", {}, "Ficha"),
      parts.map((part, index) => partFields(part, index)),
      suggestions("known", PARTS),
      h("small", {}, "Si necesitas más huecos, guarda y vuelve a entrar."),
    ),
    h("label", {}, "Notas", h("textarea", { name: "notes", rows: 4, maxlength: limits.long }, v.notes)),
  ];
}

export function editVehicle({ vehicles, params: [code], actions }) {
  const saved = vehicles.find((v) => v.code === code);
  if (code && !saved) {
    return null;
  }
  const isNew = !saved;
  const record = { type: "vehicle", code: code ?? newCode(), seen: saved?.version ?? NOTHING };
  const problem = problemLine();
  const page = `/vehiculos/${record.code}`;
  const submit = async (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    try {
      const value = vehicleOf(Object.fromEntries(data), data.getAll("part"), data.getAll("detail"));
      await actions.save([{ ...record, value }]);
      actions.go(page, isNew ? "Vehículo guardado." : "Cambios guardados.");
    } catch (error) {
      complain(problem, error);
    }
  };
  const remove = async () => {
    try {
      await actions.save([{ ...record, value: null }]);
      actions.go("/vehiculos", "Vehículo borrado.");
    } catch (error) {
      complain(problem, error);
    }
  };
  const warning = saved && `Se borrarán ${saved.name} y todos sus gastos (${saved.uses}).`;
  return {
    title: isNew ? "Añadir vehículo" : "Cambiar datos",
    back: isNew ? "/vehiculos" : page,
    isForm: true,
    body: [
      h("form", { submit }, vehicleFields(saved ?? EMPTY_VEHICLE), problem, h("button", {}, "Guardar vehículo")),
      saved && deletion("Borrar vehículo", warning, remove),
    ],
  };
}

/* Expenses */

const SHORT = { fuel: ["amount", "day", "units", "price"] };
const LONG = { upkeep: ["work", "km", "place", "note"], due: ["km", "due", "place", "note"] };
const shortOf = (kind) => SHORT[groupOf(kind)] ?? ["amount", "day"];
const longOf = (kind) => LONG[groupOf(kind)] ?? ["km", "place", "note"];

function expenseField(name, fields, kind, vehicle) {
  const { limits } = catalog;
  const value = fields[name];
  const isUpkeep = groupOf(kind) === "upkeep";
  const decimal = { name, value, inputmode: "decimal", autocomplete: "off" };
  const label = (text, attributes, ...more) => h("label", {}, text, h("input", { name, value, ...attributes }), more);
  switch (name) {
    case "amount":
      return label("Importe en €", { ...decimal, placeholder: isUpkeep && "Sin coste", required: !isUpkeep });
    case "day":
      return label("Fecha", { type: "date", max: today(), required: true });
    case "units":
      return label("Litros", decimal);
    case "price":
      return label("€ por litro", decimal);
    case "work": {
      const hint = { placeholder: "Por ejemplo, cambio de ruedas", list: "works", maxlength: limits.short };
      return label("Qué se ha hecho", hint, suggestions("works", WORKS));
    }
    case "km": {
      const last = vehicle.last_km > 0 && h("small", {}, `Los últimos: ${show(vehicle.last_km)}`);
      return label("Kilómetros", { inputmode: "numeric", autocomplete: "off" }, last);
    }
    case "due":
      return label("Vence el", { type: "date" }, h("small", {}, "Te avisaremos en el inicio."));
    case "place":
      return label("Sitio", { maxlength: limits.short });
    default:
      return h("label", {}, "Nota", h("textarea", { name, rows: isUpkeep ? 5 : 2, maxlength: limits.long }, value));
  }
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

// Draws the fields of a kind. After reading photos, only those to look at are open and the rest are in a summary.
function expenseFields({ fields, kind, vehicle, look, changeKind }) {
  const draw = (names) => {
    const pair = shortOf(kind).filter((name) => names.includes(name));
    const under = longOf(kind).filter((name) => names.includes(name));
    const one = (name) => expenseField(name, fields, kind, vehicle);
    return [pair.length > 0 && h("div.pair", {}, pair.map(one)), under.map(one)];
  };
  const all = [...shortOf(kind), ...longOf(kind)];
  const full =
    groupOf(kind) === "fuel" &&
    h(
      "label.check",
      {},
      h("input", { type: "checkbox", name: "is_full", checked: Boolean(fields.is_full) }),
      "He llenado el depósito",
    );
  if (!look) {
    return [draw(all), full];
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
      "details",
      {},
      h("summary.button.secondary", {}, isOpen ? "Cambiar otros datos" : "Cambiar algo"),
      h("div.fields", {}, !isKindOpen && select, draw(rest)),
    ),
  ];
}

// Returns the change of the vehicle when its insurance or its inspection ends later than what was known.
function dueChange(vehicle, kind, due) {
  const { code, version, last_km: _last, uses: _uses, ...value } = vehicle;
  const field = DUE_FIELDS[kind];
  const isLater = due && due > (value[field] ?? "");
  return isLater ? [{ type: "vehicle", code, seen: version, value: { ...value, [field]: due } }] : [];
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
      form.querySelector("details")?.setAttribute("open", "");
      complain(problem, error);
    }
  };
  const form = h(style, { submit }, inside, attached, problem, button);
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
    h("h2", {}, "Con fotos"),
    h("p", {}, hint),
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
  const tiles = Object.keys(catalog.kinds).map((kind) =>
    h("a.card", { href: `/apuntar/${code}/${kind}` }, icon(kind), h("b", {}, nameOf(kind))),
  );
  return {
    title: "¿Qué quieres apuntar?",
    back: "/apuntar",
    close: "/",
    isForm: true,
    body: [
      vehicleLine(vehicle),
      catalog.reads ? photoForm(vehicle, actions) : h("div.card", {}, h("h2", {}, "Con fotos"), h("p", {}, noPhotos)),
      h("h2", {}, "A mano"),
      h("div.tiles", {}, tiles),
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
