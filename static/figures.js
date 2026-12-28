// Numbers and dates: how people write them, how they are shown and what is worked out from them.

const MONTHS = [
  "enero",
  "febrero",
  "marzo",
  "abril",
  "mayo",
  "junio",
  "julio",
  "agosto",
  "septiembre",
  "octubre",
  "noviembre",
  "diciembre",
];
const WEEKDAYS = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"];
const SHORT_MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic"];
const GROUPED = /^\d{1,3}(\.\d{3})+$/;
const NUMBER = /^(\d{1,9})(?:[.,](\d{1,3}))?$/;
const DAY_MS = 24 * 60 * 60 * 1000;
export const YEAR_DAYS = 365;
const CHART_MONTHS = 6;
export const CHART_DOTS = 8;
// The dots are worth a round number of euros.
const CHART_STEP = 1000;
// It keeps the symbol in the same line as the amount.
const NO_BREAK_SPACE = "\u00a0";

export function today(now = new Date()) {
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((part) => `${part}`.padStart(2, "0")).join("-");
}

export function daysLeft(day, now = today()) {
  return Math.round((Date.parse(day) - Date.parse(now)) / DAY_MS);
}

// Reads a number written the Spanish way, or with a decimal point. Returns it without decimals: 1,43 is 143.
export function parse(text, decimals) {
  const plain = text.replace(/\s/g, "");
  const [whole, ...rest] = plain.split(",");
  const isGrouped = (rest.length || !decimals) && GROUPED.test(whole);
  const found = NUMBER.exec([isGrouped ? whole.replaceAll(".", "") : whole, ...rest].join(","));
  if (!found) {
    return null;
  }
  const fraction = found[2] ?? "";
  // Only zeros may go after the last decimal.
  return Number(fraction.slice(decimals)) ? null : Number(found[1] + fraction.slice(0, decimals).padEnd(decimals, "0"));
}

// Writes a number the Spanish way: 143 with two decimals is 1,43.
export function show(number, decimals = 0) {
  const digits = { minimumFractionDigits: decimals, maximumFractionDigits: decimals, useGrouping: "always" };
  return new Intl.NumberFormat("es", digits).format(number / 10 ** decimals);
}

export function euros(cents) {
  return `${show(cents, 2)}${NO_BREAK_SPACE}€`;
}

// The year is only written if it is another one.
export function showDay(day, now = today()) {
  const [year, month, number] = day.split("-").map(Number);
  const text = `${number} ${SHORT_MONTHS[month - 1]}`;
  return year === Number(now.slice(0, 4)) ? text : `${text} ${year}`;
}

export function showLongDay(day, now = today()) {
  const [year, month, number] = day.split("-").map(Number);
  const text = `${WEEKDAYS[new Date(day).getUTCDay()]}, ${number} de ${MONTHS[month - 1]}`;
  return year === Number(now.slice(0, 4)) ? text : `${text} de ${year}`;
}

export function dayBefore(day) {
  return new Date(Date.parse(day) - DAY_MS).toISOString().slice(0, 10);
}

export function showMonth(month) {
  const [year, number] = month.split("-");
  const name = MONTHS[number - 1];
  return `${name[0].toUpperCase()}${name.slice(1)} ${year}`;
}

// Leaves out what another owner paid.
export const paid = (expenses) => expenses.filter((expense) => !expense.is_before);

export function total(expenses) {
  return paid(expenses).reduce((sum, expense) => sum + expense.cents, 0);
}

// Returns the cents for each value of a field, the highest first.
export function addUp(expenses, field) {
  const sums = new Map();
  for (const expense of paid(expenses)) {
    sums.set(expense[field], (sums.get(expense[field]) ?? 0) + expense.cents);
  }
  return [...sums].sort((a, b) => b[1] - a[1]);
}

export function previousMonth(month, back = 1) {
  const [year, number] = month.split("-").map(Number);
  const months = year * 12 + number - 1 - back;
  return [Math.floor(months / 12), String((months % 12) + 1).padStart(2, "0")].join("-");
}

// Returns the last months as columns of dots, and how many euros a dot is.
export function chart(expenses, now = today()) {
  const sums = new Map(addUp(paid(expenses).map((e) => ({ cents: e.cents, month: e.day.slice(0, 7) })), "month"));
  const months = Array.from({ length: CHART_MONTHS }, (_, i) => previousMonth(now.slice(0, 7), CHART_MONTHS - 1 - i));
  const spent = months.map((month) => sums.get(month) ?? 0);
  const dot = Math.max(1, Math.ceil(Math.max(...spent) / (CHART_DOTS * CHART_STEP))) * CHART_STEP;
  const columns = months.map((month, index) => ({
    name: SHORT_MONTHS[month.slice(5) - 1],
    euros: show(Math.round(spent[index] / 100)),
    dots: spent[index] ? Math.max(1, Math.round(spent[index] / dot)) : 0,
  }));
  return { columns, dot: show(dot / 100), cents: spent.reduce((sum, cents) => sum + cents, 0) };
}

// Compares this month with the previous one up to the same day.
export function versusLastMonth(expenses, now = today()) {
  const thisMonth = now.slice(0, 7);
  const lastMonth = previousMonth(thisMonth);
  const before = paid(expenses).filter((e) => e.day.startsWith(lastMonth) && e.day.slice(8) <= now.slice(8));
  if (!before.length) {
    return null;
  }
  const change = total(expenses.filter((e) => e.day.startsWith(thisMonth))) - total(before);
  const amount = Math.round(Math.abs(change) / 100);
  const words = `${show(amount)}${NO_BREAK_SPACE}€ ${change > 0 ? "más" : "menos"}`;
  return [amount ? words : "Lo mismo", MONTHS[lastMonth.slice(5) - 1]];
}

// Returns the hundredths of a liter and the kilometers between each two full tanks of one vehicle.
export function consumption(expenses) {
  const fills = expenses.filter((e) => e.kind === "repostaje" && e.km).sort((a, b) => a.km - b.km);
  const trips = [];
  let used = 0;
  let start = null;
  for (const fill of fills) {
    used += fill.hundredths ?? 0;
    if (fill.is_full) {
      if (start !== null && used && fill.km > start) {
        trips.push([used, fill.km - start]);
      }
      used = 0;
      start = fill.km;
    }
  }
  return trips;
}

export function per100Km(trips) {
  if (!trips.length) {
    return null;
  }
  const [used, km] = trips.reduce((sum, trip) => [sum[0] + trip[0], sum[1] + trip[1]]);
  // Hundredths of a liter for each kilometer are liters for each 100 kilometers.
  return show(Math.round((used * 10) / km), 1);
}

// Returns what the last liter cost, and the first one in a year. All have to be of the same fuel, the latest first.
export function literPrices(fills, now = today()) {
  const measured = paid(fills).filter((e) => (e.price || (e.hundredths && e.cents)) && daysLeft(e.day, now) > -YEAR_DAYS);
  const prices = measured.map(({ day, vehicle, price, cents, hundredths }) => ({
    day,
    vehicle,
    // The one of the pump is exact. Working it out may be a thousandth away, because the liters are rounded.
    price: price || Math.round((cents * 1000) / hundredths),
  }));
  return { last: prices[0], first: prices.length > 1 ? prices.at(-1) : null };
}

const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
// Without their endings, "cambiar" and "cambio" are the same. The short words stay whole.
const ENDINGS = /^(.{4,}?)(?:aciones|acion|iones|cion|ion|ados|adas|ado|ada|ar|er|ir|os|as|es|o|a|e|s)$/;
const rootOf = (word) => word.replace(ENDINGS, "$1");
const SAME_THING = [
  ["rued", "neumatic", "cubiert"],
  ["escobill", "limpiaparabris"],
  ["bombill", "lampar"],
];
// Words that do not help to find anything, because almost every work is a change.
const EMPTY_WORDS = new Set(["cambi", "sustitu", "reemplaz", "de", "del", "el", "la", "los", "las", "un", "una", "y"]);

// Returns, for each word that is searched, the roots that are good for it.
function rootsOf(wanted) {
  const roots = plain(wanted).split(/\s+/).filter(Boolean).map(rootOf);
  const useful = roots.filter((root) => !EMPTY_WORDS.has(root));
  return (useful.length ? useful : roots).map((root) => SAME_THING.find((same) => same.includes(root)) ?? [root]);
}

const hasSome = (text, roots) => roots.some((root) => plain(text).includes(root));

// Whether a text has every word that is searched, or another that means the same.
export const matches = (text, wanted) => rootsOf(wanted).every((roots) => hasSome(text, roots));

// Returns the lines of a note with some word that is searched.
export function excerpt(note, wanted) {
  const words = rootsOf(wanted);
  const lines = note.split("\n").filter((line) => words.some((roots) => hasSome(line, roots)));
  return lines.join(" · ");
}
