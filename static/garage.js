// Where a vehicle is changed: its own data in a screen, and the rest in small windows over it.

import { catalog } from "./catalog.js";
import { newCode, NOTHING } from "./copy.js";
import { h, icon, spoken } from "./dom.js";
import { show } from "./figures.js";
import { inspectionOf, insuranceOf, notesOf, partOf, vehicleOf } from "./forms.js";
import { bigInput, deletion, plateInput, row } from "./parts.js";
import { complain, problemLine, suggestions, vehicleChange } from "./saving.js";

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

/* The data of the vehicle */

const drawingOf = (iconName, color) => [
  icon(iconName, color),
  h("span.pill", {}, `${catalog.vehicles[iconName]} · Cambiar`),
];

function drawingFields(v) {
  const summary = h("summary", {}, drawingOf(v.icon, v.color));
  const drawings = Object.entries(catalog.vehicles).map(([key, name]) => {
    const input = h("input", { type: "radio", name: "icon", value: key, checked: key === v.icon });
    return h("label", {}, input, icon(key), h("small", {}, name));
  });
  const box = h("details.drawing", {}, summary, h("div.icons", { role: "radiogroup", "aria-label": "Dibujo" }, drawings));
  const colors = Object.entries(catalog.colors).map(([key, [name, tone]]) => {
    const input = h("input", { type: "radio", name: "color", value: key, checked: key === v.color, "aria-label": name });
    const circle = h("label", {}, input);
    circle.style.setProperty("--tone", tone);
    return circle;
  });
  const change = ({ currentTarget, target }) => {
    const chosen = new FormData(currentTarget.closest("form"));
    summary.replaceChildren(...drawingOf(chosen.get("icon"), chosen.get("color")));
    if (target.name === "icon") {
      box.open = false;
    }
  };
  return h("div.fields", { change }, box, h("div.colors", { role: "radiogroup", "aria-label": "Color" }, colors));
}

function vehicleFields(v, km) {
  const { limits } = catalog;
  const fuels = catalog.fuels.map((fuel) =>
    h("label.pill", {}, h("input", { type: "radio", name: "fuel", value: fuel, checked: fuel === v.fuel }), fuel),
  );
  const name = { name: "name", value: v.name, maxlength: limits.name, placeholder: "Por ejemplo, Passat" };
  return [
    drawingFields(v),
    h("label.title", {}, "Nombre", h("input", { ...name, required: true, autocomplete: "off" })),
    h("label.centered", {}, "Matrícula", plateInput({ name: "plate", value: v.plate, maxlength: limits.plate })),
    h(
      "label.centered",
      {},
      "Kilómetros",
      bigInput({ name: "km", value: km, placeholder: "0", inputmode: "numeric" }, "km"),
      h("small", {}, "Se ponen al día con cada gasto."),
    ),
    h("fieldset", {}, h("legend", {}, "Combustible"), h("div.pills", {}, fuels)),
    h("div.rows", {}, row("Lo compraste el", { type: "date", name: "bought_on", value: v.bought_on })),
    h("small", {}, "Los gastos de antes se guardan, pero no suman. Si no pones fecha, suman todos."),
  ];
}

export function editVehicle({ vehicles, params: [code], actions }) {
  const saved = vehicles.find((v) => v.code === code);
  if (code && !saved) {
    return null;
  }
  const isNew = !saved;
  const vehicle = saved ?? { ...EMPTY_VEHICLE, code: newCode(), version: NOTHING };
  const km = saved?.last_km ? show(saved.last_km) : "";
  const problem = problemLine();
  const page = `/vehiculos/${vehicle.code}`;
  const submit = async (event) => {
    event.preventDefault();
    const typed = Object.fromEntries(new FormData(event.target));
    try {
      const value = vehicleOf(typed);
      // What comes from an expense goes away with it, so it is only kept here if somebody writes it.
      const fields = typed.km === km ? { ...value, km: vehicle.km } : value;
      await actions.save([vehicleChange(vehicle, fields)]);
      actions.go(page, isNew ? "Vehículo guardado." : "Cambios guardados.");
    } catch (error) {
      complain(problem, error);
    }
  };
  const remove = async () => {
    try {
      await actions.save([{ ...vehicleChange(vehicle), value: null }]);
      actions.go("/vehiculos", "Vehículo borrado.");
    } catch (error) {
      complain(problem, error);
    }
  };
  const warning = saved && `Se borrarán ${saved.name} y todos sus gastos (${saved.uses}).`;
  return {
    title: isNew ? "Añadir vehículo" : "Datos del vehículo",
    back: isNew ? "/vehiculos" : page,
    isForm: true,
    body: [
      h("form", { submit }, vehicleFields(vehicle, km), problem, h("div.foot", {}, h("button", {}, "Guardar vehículo"))),
      saved && deletion("Borrar vehículo", warning, remove),
    ],
  };
}

/* Small windows */

// Opens a window to change something of the vehicle. "read" returns the new fields from what is written.
function openWindow({ vehicle, actions, title, fields, read, removal }) {
  const problem = problemLine();
  const save = async (changed, notice) => {
    try {
      await actions.save([vehicleChange(vehicle, changed())]);
      await actions.stay(notice);
    } catch (error) {
      complain(problem, error);
    }
  };
  const submit = (event) => {
    event.preventDefault();
    const typed = Object.fromEntries(new FormData(event.target));
    void save(() => read(typed), "Cambios guardados.");
  };
  const remove = () => void save(() => removal.fields, removal.notice);
  const shut = h("button.tool", { type: "button", click: () => dialog.close() }, icon("close"), spoken("Cerrar sin guardar"));
  const dialog = h(
    "dialog",
    { "aria-label": title, close: () => dialog.remove() },
    h(
      "form",
      { submit },
      h("div.top", {}, h("h2", {}, title), shut),
      fields,
      problem,
      h("button", {}, "Guardar"),
      removal && h("button.danger", { type: "button", click: remove }, removal.label),
    ),
  );
  // Inside the screen, so that it goes away with it.
  document.querySelector("main").append(dialog);
  dialog.showModal();
}

const dueField = (name, value) => h("label.title", {}, "Vence el", h("input", { type: "date", name, value }));

export function changeInsurance(vehicle, actions) {
  const maxlength = catalog.limits.short;
  const field = (label, name) =>
    h("label", {}, label, h("input", { name, value: vehicle[name], maxlength, autocomplete: "off" }));
  const fields = [
    dueField("insurance_due", vehicle.insurance_due),
    field("Aseguradora", "insurer"),
    field("Póliza", "policy"),
  ];
  openWindow({ vehicle, actions, title: "Seguro", fields, read: insuranceOf });
}

export function changeInspection(vehicle, actions) {
  const fields = dueField("inspection_due", vehicle.inspection_due);
  openWindow({ vehicle, actions, title: "ITV", fields, read: inspectionOf });
}

export function changeNotes(vehicle, actions) {
  const about = { name: "notes", rows: 7, maxlength: catalog.limits.long, "aria-label": "Notas" };
  openWindow({ vehicle, actions, title: "Notas", fields: h("textarea", about, vehicle.notes), read: notesOf });
}

// Without a position, it adds a new one.
export function changePart(vehicle, actions, position = vehicle.parts.length) {
  const { parts } = vehicle;
  const [name, detail] = parts[position] ?? ["", ""];
  const isNew = position === parts.length;
  const common = { maxlength: catalog.limits.short, autocomplete: "off" };
  const fields = [
    h("label", {}, "Qué es", h("input", { ...common, name: "part", value: name, required: true, placeholder: "Bombillas", list: "known" })),
    h("label.title", {}, "Cuál lleva", h("input", { ...common, name: "detail", value: detail, placeholder: "H4" })),
    suggestions("known", PARTS),
  ];
  const removal = { label: "Borrar dato", notice: "Dato borrado.", fields: { parts: parts.toSpliced(position, 1) } };
  openWindow({
    vehicle,
    actions,
    title: isNew ? "Añadir dato" : "Cambiar dato",
    fields,
    read: (typed) => ({ parts: parts.toSpliced(position, 1, partOf(typed)) }),
    removal: !isNew && removal,
  });
}
