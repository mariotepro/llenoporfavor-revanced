// What all the forms share when they save something, or cannot.

import { h } from "./dom.js";
import { Mistake } from "./forms.js";

const NOT_KEPT = "No hemos podido guardarlo en este móvil. Libera espacio y prueba otra vez.";

export const problemLine = (text = "") => h("p.problem", { role: "alert", hidden: !text }, text);
export const suggestions = (id, options) => h("datalist", { id }, options.map((option) => h("option", {}, option)));

export function complain(line, error) {
  if (!(error instanceof Mistake)) {
    console.warn("Not saved in this phone", error);
  }
  line.textContent = error instanceof Mistake ? error.message : NOT_KEPT;
  line.hidden = false;
  line.scrollIntoView({ block: "center" });
}

// Returns the change of some fields of a vehicle. The others stay as they are.
export function vehicleChange(vehicle, fields) {
  const { code, version, last_km: _last, uses: _uses, ...value } = vehicle;
  return { type: "vehicle", code, seen: version, value: { ...value, ...fields } };
}
