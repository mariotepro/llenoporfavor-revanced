// Kinds, limits and options that the server also applies.
export const catalog = JSON.parse(document.getElementById("catalog").textContent);

export const nameOf = (kind) => catalog.kinds[kind][0];
export const groupOf = (kind) => catalog.kinds[kind][1];
