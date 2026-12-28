// What all the forms share when they save something, or cannot.

import { h, icon } from "./dom.js";
import { Mistake } from "./forms.js";
import { notify } from "./notice.js";

const NOT_KEPT = "No hemos podido guardarlo en este móvil. Libera espacio y prueba otra vez.";

export const suggestions = (id, options) => h("datalist", { id }, options.map((option) => h("option", {}, option)));

// Says what to do next to the field that is wrong.
function pointOut({ field, hint }, form) {
  const input = form.elements[field];
  const box = input.closest(".ask");
  box.querySelector(".bad")?.remove();
  const bad = h("span.bad", { role: "alert" }, icon("warn"), h("span", {}, hint));
  [...box.children].find((child) => child.contains(input)).before(bad);
  input.addEventListener("input", () => bad.remove(), { once: true });
  input.closest("details")?.setAttribute("open", "");
  input.focus();
}

export function complain(error, form) {
  if (error instanceof Mistake) {
    pointOut(error, form);
    return;
  }
  console.warn("Not saved in this phone", error);
  notify(NOT_KEPT, { isProblem: true });
}

// Returns the change of some fields of a vehicle. The others stay as they are.
export function vehicleChange(vehicle, fields) {
  const { code, version, last_km: _last, uses: _uses, ...value } = vehicle;
  return { type: "vehicle", code, seen: version, value: { ...value, ...fields } };
}
