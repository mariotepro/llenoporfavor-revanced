// Kinds, limits and options that the server also applies.
export const catalog = JSON.parse(document.getElementById("catalog").textContent);

export const nameOf = (kind) => catalog.kinds[kind][0];
export const groupOf = (kind) => catalog.kinds[kind][1];

// The groups in which the kinds of expense are chosen and added up. Fuel has its own.
export const KIND_GROUPS = {
  "En ruta": ["parking", "peaje", "multa", "otro"],
  Taller: ["mantenimiento", "reparacion", "neumaticos", "revision"],
  Papeles: ["seguro", "itv", "impuesto", "compra"],
};
