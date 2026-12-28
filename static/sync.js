// Sends the changes of the phone to the server and brings what other phones have changed.

import { receive, toSend } from "./copy.js";
import {
  currentUser,
  enter,
  forgetCopy,
  forgetUnusedPhotos,
  keepRefusedPhoto,
  keepSentPhoto,
  opened,
  photoOf,
  readCopy,
  unsentPhotos,
  updateCopy,
} from "./store.js";

const TIMEOUT_MS = 10_000;
// The photos are big, and Claude takes a while to read them.
const PHOTOS_TIMEOUT_MS = 60_000;
const MAX_ROUNDS = 50;
const SIGN_IN = "/entrar";
const CHANGE_PASSWORD = "/contrasena";

// "hasPhotos" is that there is coverage, but some photo has not been sent.
export const connection = { isReachable: navigator.onLine, hasPhotos: false };

async function call(path, options = {}, timeout = TIMEOUT_MS) {
  const answer = await fetch(path, { ...options, signal: AbortSignal.timeout(timeout) });
  if (answer.status === 401) {
    await leaveFor((await answer.json()).go_to);
  }
  if (!answer.ok) {
    throw Object.assign(new Error(`${path} answered ${answer.status}`), { status: answer.status });
  }
  return answer;
}

async function leaveFor(asked) {
  const page = asked === CHANGE_PASSWORD ? CHANGE_PASSWORD : SIGN_IN;
  if (asked === SIGN_IN) {
    await forgetCopy();
  }
  location.replace(page);
  // Nothing else has to happen in a page that is being left.
  await new Promise(() => {});
}

async function session() {
  return (await call("/sesion")).json();
}

async function send(path, body, headers = {}, timeout = TIMEOUT_MS) {
  const { token } = await session();
  return call(path, { method: "POST", body, headers: { ...headers, "X-CSRFToken": token } }, timeout);
}

async function sendChanges(token) {
  const { copy, result: changes } = await updateCopy(toSend);
  const answer = await call("/sincronizar", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": token },
    body: JSON.stringify({ digest: copy.digest, changes }),
  });
  const received = await answer.json();
  await updateCopy((latest) => receive(latest, changes, received));
  return changes.length > 0 || received.data !== null;
}

// The photos go after their expenses, so that one that fails does not stop what was written, nor the other photos.
// Returns whether none has failed.
async function sendPhotos(token) {
  const used = photosInUse(await readCopy());
  let areSent = true;
  for (const photo of (await unsentPhotos()).filter(({ code }) => used.has(code))) {
    try {
      await sendPhoto(token, photo);
    } catch (error) {
      console.warn("Photo not sent", error);
      areSent = false;
    }
  }
  return areSent;
}

async function sendPhoto(token, photo) {
  const blob = await opened(photo);
  if (!blob) {
    return;
  }
  const options = { method: "POST", headers: { "X-CSRFToken": token }, body: blob };
  const { saved } = await (await call(`/fotos/${photo.code}`, options, PHOTOS_TIMEOUT_MS)).json();
  await (saved ? keepSentPhoto(photo.code, blob) : keepRefusedPhoto(photo, blob));
}

function photosInUse({ vehicles, expenses, changes }) {
  const all = [...vehicles, ...expenses, ...changes.map((change) => change.value)];
  return new Set(all.flatMap((value) => value?.photos ?? value?.photo ?? []));
}

// Returns a photo of an expense or a vehicle. Those of other phones are brought the first time that they are seen.
export async function openPhoto(code) {
  const kept = await photoOf(code);
  if (kept) {
    return kept;
  }
  const photo = await (await call(`/fotos/${code}`, {}, PHOTOS_TIMEOUT_MS)).blob();
  await keepSentPhoto(code, photo).catch((error) => console.warn("Photo not kept", error));
  return photo;
}

async function exchange() {
  const { user, token, files } = await session();
  // The changes of a person never go to the account of another.
  if (user.id !== currentUser() || !(await readCopy())) {
    await enter(user);
  }
  // A new version of the app has another address, so the browser downloads it.
  navigator.serviceWorker?.register(`/sw.js?v=${files}`).catch((error) => console.warn("Not kept", error));
  let hasNews = false;
  let rounds = 0;
  do {
    hasNews = (await sendChanges(token)) || hasNews;
    rounds += 1;
  } while (rounds < MAX_ROUNDS && (await readCopy()).changes.some((change) => !change.problem));
  const areSent = await sendPhotos(token);
  await forgetUnusedPhotos(photosInUse(await readCopy()));
  return { hasNews, areSent };
}

let running = null;
let isAsked = false;

async function run() {
  let hasNews = false;
  do {
    isAsked = false;
    try {
      const done = await exchange();
      hasNews ||= done.hasNews;
      // The coverage may have been lost just after the last answer.
      connection.isReachable = navigator.onLine;
      connection.hasPhotos = !done.areSent;
    } catch (error) {
      console.warn("The server does not answer", error);
      connection.isReachable = false;
    }
  } while (isAsked && connection.isReachable);
  running = null;
  return hasNews;
}

// Only one exchange at a time. What changes meanwhile goes in another one.
export function synchronize() {
  isAsked = true;
  running ??= run();
  return running;
}

// Returns what the photos say, or why they could not be read.
export async function askClaude(photos, vehicle) {
  const form = new FormData();
  photos.forEach((photo) => form.append("photos", photo, "foto.jpg"));
  form.append("fuel", vehicle.fuel);
  form.append("km", vehicle.last_km || "");
  return (await send("/leer", form, {}, PHOTOS_TIMEOUT_MS)).json();
}

export async function closeSession() {
  await send("/salir", null);
}

// Opens a page that needs a form of the server.
export async function openWithForm(path) {
  const { token } = await session();
  const form = document.createElement("form");
  const input = document.createElement("input");
  Object.assign(form, { method: "post", action: path, hidden: true });
  Object.assign(input, { name: "csrf_token", value: token });
  form.append(input);
  document.body.append(form);
  form.submit();
}
