// Copy of the data that the phone keeps, with the changes that the server does not have yet.
//
// Each change replaces a whole vehicle or expense. It says which versions it may replace, so the server notices when the
// same has been changed from another phone, and then the person chooses.

import { catalog } from "./catalog.js";

const LISTS = { vehicle: "vehicles", expense: "expenses" };
// Version of what the server does not have.
export const NOTHING = "";

export function newCode() {
  return crypto.randomUUID();
}

export function emptyCopy(user) {
  return { user, digest: null, vehicles: [], expenses: [], changes: [] };
}

export const isSame = (change, { type, code }) => change.type === type && change.code === code;

// Returns what the server had the last time.
export function inServer(copy, { type, code }) {
  return copy[LISTS[type]].find((record) => record.code === code) ?? null;
}

function withChanges(copy, type) {
  const records = new Map(copy[LISTS[type]].map((record) => [record.code, record]));
  for (const { code, version, value } of copy.changes.filter((change) => change.type === type)) {
    if (value) {
      records.set(code, { ...value, code, version });
    } else {
      records.delete(code);
    }
  }
  return [...records.values()];
}

// Whether it was paid before the person bought the vehicle.
export const isBefore = (expense, vehicle) => Boolean(vehicle.bought_on) && expense.day < vehicle.bought_on;

// Returns the vehicles and the expenses as the person has left them, the latest expenses first.
export function view(copy) {
  const vehicles = new Map(withChanges(copy, "vehicle").map((v) => [v.code, { ...v, last_km: v.km ?? 0, uses: 0 }]));
  const all = withChanges(copy, "expense").filter((expense) => vehicles.has(expense.vehicle));
  // The mark is only for the screens, so it does not go into the copy.
  const expenses = all.map((expense) => ({ ...expense }));
  for (const expense of expenses) {
    const vehicle = vehicles.get(expense.vehicle);
    vehicle.uses += 1;
    vehicle.last_km = Math.max(vehicle.last_km, expense.km ?? 0);
    expense.is_before = isBefore(expense, vehicle);
  }
  // Those of the same day stay in the order they were added, so turning the list first puts the last one above.
  expenses.reverse();
  expenses.sort((a, b) => (a.day < b.day) - (a.day > b.day));
  return { vehicles: [...vehicles.values()], expenses };
}

// Writes down a change. The version seen is the one that the person had in front, or nothing if it is new.
export function change(copy, { type, code, value, seen }) {
  const before = copy.changes.find((other) => isSame(other, { type, code }));
  const next = { type, code, value, version: newCode(), bases: [seen], isSent: false, problem: null };
  if (before?.version === seen) {
    // If it was sent and the answer got lost, the server may have any of them.
    next.bases = before.isSent ? [...before.bases, seen] : before.bases;
  }
  if (before) {
    copy.changes[copy.changes.indexOf(before)] = next;
  } else {
    copy.changes.push(next);
  }
  if (type === "vehicle" && !value) {
    const mine = new Set(withChanges(copy, "expense").filter((e) => e.vehicle === code).map((e) => e.code));
    const deleted = new Set(copy.expenses.filter((e) => e.vehicle === code).map((e) => e.code));
    copy.changes = copy.changes.filter((other) => other.type === "vehicle" || !(mine.has(other.code) || deleted.has(other.code)));
  }
}

// Writes down a change and returns the one that undoes it.
export function changeBack(copy, one) {
  const { type, code } = one;
  const found = withChanges(copy, type).find((record) => record.code === code);
  change(copy, one);
  const { version: seen } = copy.changes.find((other) => isSame(other, one));
  if (!found) {
    return { type, code, value: null, seen };
  }
  const { code: _code, version: _version, ...value } = found;
  return { type, code, value, seen };
}

// Marks and returns the next changes for the server. Those with a problem wait for the person.
export function toSend(copy) {
  const next = copy.changes.filter((one) => !one.problem).slice(0, catalog.changes);
  return next.map((one) => {
    one.isSent = true;
    const { type, code, version, bases, value } = one;
    return { type, code, version, bases, value, expenses: copy.expenses.filter((e) => e.vehicle === code).length };
  });
}

// Writes down the answer of the server to some changes, which may have changed again since they were sent.
export function receive(copy, sent, { results, digest, data }) {
  sent.forEach((one, index) => {
    const mine = copy.changes.find((other) => isSame(other, one));
    if (mine && results[index] !== "saved" && mine.version === one.version) {
      mine.problem = results[index];
    } else if (mine?.version === one.version) {
      copy.changes.splice(copy.changes.indexOf(mine), 1);
    } else if (mine && results[index] === "saved") {
      mine.bases = [one.version];
    }
  });
  if (data) {
    Object.assign(copy, data, { digest });
  }
  // The same change made in two phones is not a conflict.
  copy.changes = copy.changes.filter((mine) => !(mine.problem && mine.value && isAlreadyThere(copy, mine)));
}

function isAlreadyThere(copy, { type, code, value }) {
  const other = inServer(copy, { type, code });
  return other && Object.keys(value).every((field) => JSON.stringify(value[field]) === JSON.stringify(other[field]));
}

// Keeps what is in this phone, even if it has to be saved again.
export function keepMine(copy, conflict) {
  const mine = copy.changes.find((other) => isSame(other, conflict));
  mine.bases = [inServer(copy, conflict)?.version ?? NOTHING];
  mine.problem = null;
}

// Forgets a change of this phone, so what the server has is seen again.
export function keepOther(copy, conflict) {
  copy.changes = copy.changes.filter((other) => !isSame(other, conflict));
}
