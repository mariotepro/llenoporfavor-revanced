// What people write in the forms of the vehicles and the expenses, checked before it is saved.

import { catalog, groupOf } from "./catalog.js";
import { consumption, euros, parse, per100Km, show, today } from "./figures.js";

const { limits } = catalog;
// The pump rounds the amount.
const ROUNDING = 2;
const DECIMALS = { cents: 2, km: 0, hundredths: 2, price: 3 };
// What each group of expenses should have, besides the day and the amount.
const EXPECTED = { fuel: ["units", "km"], upkeep: ["work", "km"], due: ["due"], other: [], unnamed: ["work"] };

// How the form asks what the expense was, for the kinds whose name is not enough.
export const WORK_NAMES = { upkeep: "Qué se ha hecho", unnamed: "Qué es" };

// Something in a field of the form is wrong. Its hint says what to do.
export class Mistake extends Error {
  constructor(name, rule, field) {
    super(`${name}: ${rule}`);
    this.field = field;
    this.hint = `${rule[0].toUpperCase()}${rule.slice(1)}`;
  }
}

function text(fields, field, name, limit = limits.short) {
  const value = (fields[field] ?? "").replaceAll("\r\n", "\n").trim();
  if (value.length > limit) {
    throw new Mistake(name, `escribe ${limit} caracteres como mucho.`, field);
  }
  return value;
}

function number(fields, field, name, unit) {
  const written = (fields[field] ?? "").trim();
  if (!written) {
    return null;
  }
  const decimals = DECIMALS[unit];
  const value = parse(written, decimals);
  if (value === null || value > limits[unit]) {
    const rule = decimals ? `con ${decimals} decimales como mucho y sin letras` : "sin decimales ni letras";
    throw new Mistake(name, `escribe un número ${rule}, ${show(limits[unit], decimals)} como mucho.`, field);
  }
  return value;
}

function day(fields, field, name) {
  const written = fields[field] ?? "";
  if (!written) {
    return null;
  }
  const [first, last] = catalog.days;
  if (!/^\d{4}-\d\d-\d\d$/.test(written) || Number.isNaN(Date.parse(written)) || written < first || written >= last) {
    throw new Mistake(name, "elige una fecha del calendario.", field);
  }
  return written;
}

// The data of the vehicle itself. The rest is changed little by little.
export function vehicleOf(fields) {
  const value = {
    name: text(fields, "name", "Nombre", limits.name),
    icon: fields.icon,
    color: fields.color,
    plate: text(fields, "plate", "Matrícula", limits.plate).toUpperCase(),
    fuel: fields.fuel,
    km: number(fields, "km", "Kilómetros", "km"),
    bought_on: day(fields, "bought_on", "Lo compraste el"),
  };
  if (!value.name) {
    throw new Mistake("Nombre", "escribe cómo llamas a este vehículo.", "name");
  }
  return value;
}

export const insuranceOf = (fields) => ({
  insurance_due: day(fields, "insurance_due", "Seguro"),
  insurer: text(fields, "insurer", "Aseguradora"),
  policy: text(fields, "policy", "Póliza"),
});

export const inspectionOf = (fields) => ({ inspection_due: day(fields, "inspection_due", "ITV") });

export const notesOf = (fields) => ({ notes: text(fields, "notes", "Notas", limits.long) });

export function partOf(fields) {
  const name = text(fields, "part", "Qué es");
  if (!name) {
    throw new Mistake("Qué es", "escribe el nombre del dato, por ejemplo «Aceite».", "part");
  }
  return [name, text(fields, "detail", "Cuál lleva")];
}

// The fields that its kind does not have are empty.
export function expenseOf(fields, kind, now = today()) {
  const group = groupOf(kind);
  const isFuel = group === "fuel";
  const isUpkeep = group === "upkeep";
  const cents = number(fields, "amount", "Importe", "cents");
  const value = {
    kind,
    day: day(fields, "day", "Fecha"),
    // Some jobs are done at home, and only the history matters.
    cents: isUpkeep ? (cents ?? 0) : cents,
    km: number(fields, "km", "Kilómetros", "km"),
    hundredths: isFuel ? number(fields, "units", "Litros", "hundredths") : null,
    price: isFuel ? number(fields, "price", "€ por litro", "price") : null,
    is_full: isFuel && Boolean(fields.is_full),
    work: isUpkeep || group === "unnamed" ? text(fields, "work", WORK_NAMES[group]) : "",
    place: text(fields, "place", "Sitio"),
    note: text(fields, "note", "Nota", limits.long),
  };
  if (!value.day || value.day > now) {
    throw new Mistake("Fecha", "elige hoy o un día anterior.", "day");
  }
  if (!value.cents && !isUpkeep) {
    throw new Mistake("Importe", "escribe cuánto has pagado, por ejemplo 45,50.", "amount");
  }
  if (group === "unnamed" && !value.work) {
    throw new Mistake("Qué es", "escribe qué has pagado, por ejemplo «Informe del vehículo».", "work");
  }
  return value;
}

// When the insurance or the inspection ends.
export function dueOf(fields, kind) {
  return groupOf(kind) === "due" ? day(fields, "due", "Vence el") : null;
}

// Returns what does not fit in an expense that could still be right.
export function doubt(value, others) {
  if (value.hundredths && value.price) {
    const expected = Math.round((value.hundredths * value.price) / 1000);
    if (Math.abs(expected - value.cents) > ROUNDING) {
      return `Con esa cantidad y ese precio salen ${euros(expected)}, no ${euros(value.cents)}.`;
    }
  }
  const read = value.km ? others.filter((other) => other.km) : [];
  if (read.some((other) => other.day < value.day && other.km > value.km)) {
    return "Ya hay un gasto anterior con más kilómetros.";
  }
  if (read.some((other) => other.day > value.day && other.km < value.km)) {
    return "Ya hay un gasto posterior con menos kilómetros.";
  }
  return "";
}

// Works out what each liter costs, so that nobody has to write it.
export function literPrice({ amount = "", units = "" }) {
  const cents = parse(amount, DECIMALS.cents);
  const hundredths = parse(units, DECIMALS.hundredths);
  return cents && hundredths ? show(Math.round((cents * 1000) / hundredths), DECIMALS.price) : "";
}

const shown = (value, unit) => (value === null ? "" : show(value, DECIMALS[unit]));

// Returns the fields of the form of a saved expense.
export function written(value) {
  return {
    ...value,
    amount: shown(value.cents, "cents"),
    km: shown(value.km, "km"),
    units: shown(value.hundredths, "hundredths"),
    price: shown(value.price, "price"),
  };
}

// Returns which fields that come from photos have to be looked at before saving, and what does not fit.
export function toCheck(fields, kind, others, now = today()) {
  const missing = ["day", "amount", ...EXPECTED[groupOf(kind)]].filter((field) => !fields[field]);
  const look = [...missing, ...(fields.doubtful ?? [])];
  let value;
  try {
    value = expenseOf(fields, kind, now);
    dueOf(fields, kind);
  } catch (error) {
    return { look: [...look, "day", "amount", "due"], problem: error.message };
  }
  const problem = doubt(value, others);
  // Without the other expenses, only the amount may not fit.
  const culprits = doubt(value, []) ? ["units", "price", "amount"] : ["km"];
  return { look: problem ? [...look, ...culprits] : look, problem };
}

// Returns something that an expense tells, compared with the previous ones of the vehicle.
export function somethingUseful(value, before) {
  const work = value.work.toLowerCase();
  const same = before.filter((e) => e.kind === value.kind && e.work.toLowerCase() === work);
  const last = same.reduce((latest, e) => (latest && latest.day >= e.day ? latest : e), null);
  if (!last || last.day > value.day) {
    return "";
  }
  if (value.kind === "repostaje") {
    const trips = consumption([...before, value]);
    const isNew = JSON.stringify(trips) !== JSON.stringify(consumption(before));
    return isNew ? `Has gastado ${per100Km(trips.slice(-1))} litros cada 100 km.` : "";
  }
  if (groupOf(value.kind) === "upkeep") {
    return value.km && last.km && value.km > last.km ? `El anterior fue hace ${show(value.km - last.km)} km.` : "";
  }
  const change = value.cents - last.cents;
  const side = change > 0 ? "más" : "menos";
  return value.kind === "seguro" && change ? `Son ${euros(Math.abs(change))} ${side} que el recibo anterior.` : "";
}
