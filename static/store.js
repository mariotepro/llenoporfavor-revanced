// What is written in the phone: the copy of the data and the photos that have not become an expense yet.

import { emptyCopy } from "./copy.js";

const COPIES = "copies";
const PHOTOS = "photos";
const USER = "user";

function finished(request) {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

let database = null;

function open() {
  const request = indexedDB.open("lleno", 2);
  request.onupgradeneeded = () => {
    request.result.createObjectStore(COPIES, { keyPath: "user.id" });
    request.result.createObjectStore(PHOTOS, { keyPath: "id" });
  };
  return finished(request);
}

async function transaction(mode) {
  database ??= open();
  return (await database).transaction([COPIES, PHOTOS], mode);
}

async function ask(name, action, mode = "readonly") {
  return finished(action((await transaction(mode)).objectStore(name)));
}

export const currentUser = () => Number(localStorage.getItem(USER)) || null;

export async function readCopy() {
  return currentUser() && ask(COPIES, (store) => store.get(currentUser()));
}

// Reads the copy, changes it and writes it at once, so that two windows do not overwrite each other.
export async function updateCopy(action) {
  const changes = await transaction("readwrite");
  const done = new Promise((resolve, reject) => {
    changes.oncomplete = resolve;
    changes.onabort = () => reject(changes.error);
  });
  const store = changes.objectStore(COPIES);
  const copy = await finished(store.get(currentUser()));
  const result = action(copy);
  store.put(copy);
  await done;
  return { copy, result };
}

export async function enter(user) {
  localStorage.setItem(USER, String(Number(user.id)));
  const copy = await readCopy();
  await ask(COPIES, (store) => store.put({ ...emptyCopy(user), ...copy, user }), "readwrite");
}

// Photos of whoever uses the app now, the oldest first.
export async function myPhotos() {
  const all = await ask(PHOTOS, (store) => store.getAll());
  return all.filter((item) => item.user === currentUser()).sort((a, b) => a.at - b.at);
}

export const keepPhotos = (item) =>
  ask(PHOTOS, (store) => store.put({ user: currentUser(), at: Date.now(), ...item }), "readwrite");
export const forgetPhotos = (id) => ask(PHOTOS, (store) => store.delete(id), "readwrite");

// Deletes everything of whoever leaves.
export async function forgetAll() {
  for (const { id } of await myPhotos()) {
    await forgetPhotos(id);
  }
  await ask(COPIES, (store) => store.delete(currentUser()), "readwrite");
  localStorage.removeItem(USER);
}

// The session was closed from another place. Only what the server does not have stays, for when the person comes back.
export async function forgetCopy() {
  if (await readCopy()) {
    await updateCopy((copy) => Object.assign(copy, emptyCopy(copy.user), { changes: copy.changes }));
  }
  localStorage.removeItem(USER);
}
