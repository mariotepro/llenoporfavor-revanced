// What is written in the phone: the copy of the data, the drafts of the expenses that start with photos, and the photos.

import { emptyCopy } from "./copy.js";

const COPIES = "copies";
const PHOTOS = "photos";
const USER = "user";
// The photos of the expenses share their place with the drafts, whose codes go before these.
// Both have the same length, so the code of a photo starts at the same point.
const UNSENT = "~1";
const SENT = "~2";
const DAY_MS = 24 * 60 * 60 * 1000;
const READ_MS = 5000;
const JPEG = { type: "image/jpeg" };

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

// Safari can lose what is inside a Blob that comes from here, so the photos are kept as bytes.
// Trying to read a lost one may never end.
function bytesOf(blob) {
  const tooSlow = new Promise((_, reject) => {
    setTimeout(() => reject(new Error("The photo cannot be read")), READ_MS);
  });
  return Promise.race([blob.arrayBuffer(), tooSlow]);
}

// The versions before 0.8 kept Blobs.
const asBlob = (kept) => (kept instanceof Blob ? kept : new Blob([kept], JPEG));

// Returns a photo that can be used, or nothing if it is lost.
export async function opened({ bytes, blob }) {
  try {
    return asBlob(bytes ?? (await bytesOf(blob)));
  } catch (error) {
    console.warn("Photo lost", error);
    return null;
  }
}

// Drafts of whoever uses the app now, the oldest first.
export async function myDrafts() {
  const all = await ask(PHOTOS, (store) => store.getAll(IDBKeyRange.upperBound(UNSENT)));
  const mine = all.filter((item) => item.user === currentUser()).sort((a, b) => a.at - b.at);
  return mine.map((item) => ({ ...item, photos: item.photos.map(asBlob) }));
}

export async function keepDraft(draft) {
  const photos = await Promise.all(draft.photos.map(bytesOf));
  await ask(PHOTOS, (store) => store.put({ user: currentUser(), at: Date.now(), ...draft, photos }), "readwrite");
}

// Changes only what the draft says. One that has just been saved or discarded does not come back.
export async function keepAnswer(id, answer) {
  const store = (await transaction("readwrite")).objectStore(PHOTOS);
  const kept = await finished(store.get(id));
  if (kept) {
    await finished(store.put({ ...kept, answer }));
  }
}

export const forgetPhotos = (id) => ask(PHOTOS, (store) => store.delete(id), "readwrite");

// Keeps a photo of an expense or a vehicle until the server has it.
export async function keepPhoto(code, blob) {
  const photo = { id: UNSENT + code, user: currentUser(), at: Date.now(), code, bytes: await bytesOf(blob) };
  await ask(PHOTOS, (store) => store.put(photo), "readwrite");
}

// Keeps only here a photo that the server does not want.
export async function keepRefusedPhoto({ id, user, at, code }, blob) {
  const photo = { id, user, at, code, bytes: await bytesOf(blob), isRefused: true };
  await ask(PHOTOS, (store) => store.put(photo), "readwrite");
}

// Keeps a photo that the server also has, to see it without coverage.
export async function keepSentPhoto(code, blob) {
  const bytes = await bytesOf(blob);
  await ask(PHOTOS, (store) => store.put({ id: SENT + code, code, bytes }), "readwrite");
  await forgetPhotos(UNSENT + code);
}

export async function photoOf(code) {
  const [sent, unsent] = await Promise.all([SENT, UNSENT].map((place) => ask(PHOTOS, (store) => store.get(place + code))));
  return (sent && (await opened(sent))) ?? (unsent && (await opened(unsent)));
}

export async function unsentPhotos() {
  const all = await ask(PHOTOS, (store) => store.getAll(IDBKeyRange.bound(UNSENT, SENT)));
  return all.filter((photo) => photo.user === currentUser() && !photo.isRefused);
}

// Forgets the photos that nothing has any more. A photo is kept before its expense or its vehicle, so the unsent ones wait for a day.
export async function forgetUnusedPhotos(used) {
  // Only the names, because all the photos together may not fit in the memory.
  const ids = await ask(PHOTOS, (store) => store.getAllKeys(IDBKeyRange.lowerBound(UNSENT)));
  for (const id of ids.filter((one) => !used.has(one.slice(UNSENT.length)))) {
    // Another window may have deleted it meanwhile.
    const photo = await ask(PHOTOS, (store) => store.get(id));
    if (id >= SENT || (photo?.user === currentUser() && photo.at < Date.now() - DAY_MS)) {
      await forgetPhotos(id);
    }
  }
}

const forgetSentPhotos = () => ask(PHOTOS, (store) => store.delete(IDBKeyRange.lowerBound(SENT)), "readwrite");

// Deletes everything of whoever leaves.
export async function forgetAll() {
  const all = await ask(PHOTOS, (store) => store.getAll(IDBKeyRange.upperBound(SENT)));
  for (const { id } of all.filter((photo) => photo.user === currentUser())) {
    await forgetPhotos(id);
  }
  await forgetSentPhotos();
  await ask(COPIES, (store) => store.delete(currentUser()), "readwrite");
  localStorage.removeItem(USER);
}

// The session was closed from another place. Only what the server does not have stays, for when the person comes back.
export async function forgetCopy() {
  if (await readCopy()) {
    await updateCopy((copy) => Object.assign(copy, emptyCopy(copy.user), { changes: copy.changes }));
  }
  await forgetSentPhotos();
  localStorage.removeItem(USER);
}
