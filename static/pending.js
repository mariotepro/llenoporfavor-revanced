"use strict";

// Expenses and photos that wait in the phone until the server has saved them.

const PHOTO_SIDE = 1800;
const PHOTO_QUALITIES = [0.8, 0.6, 0.4, 0.2];
// Together they have to fit in what the server accepts.
const PHOTO_BYTES = 550 * 1024;
const MAX_PHOTOS = 5;
const STORE = "pending";

const { body } = document;
const one = (selector, inside = document) => inside.querySelector(selector);

if ("forget" in body.dataset) {
  localStorage.removeItem("user");
  localStorage.removeItem("vehicles");
}
if (body.dataset.user) {
  localStorage.setItem("user", body.dataset.user);
}

function finished(request) {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function open() {
  const request = indexedDB.open("lleno", 1);
  request.onupgradeneeded = () => request.result.createObjectStore(STORE, { keyPath: "id" });
  return finished(request);
}

const database = open();

async function stored(mode, action) {
  return finished(action((await database).transaction(STORE, mode).objectStore(STORE)));
}

async function keep(item) {
  const whole = { photos: [], fields: null, user: localStorage.getItem("user"), at: Date.now(), ...item };
  await stored("readwrite", (store) => store.put(whole));
}

// Some browsers do not let the app store anything. Then it still works, but only with coverage.
async function tryToKeep(item) {
  try {
    await keep(item);
  } catch (error) {
    console.warn("The expense is not kept in this phone", error);
  }
}

/* Photos */

async function shrink(file) {
  const image = await createImageBitmap(file);
  const scale = Math.min(1, PHOTO_SIDE / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  // Drawing it again also leaves out where it was taken.
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  for (const quality of PHOTO_QUALITIES) {
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
    if (blob.size <= PHOTO_BYTES) {
      return blob;
    }
  }
  throw new Error("The photo is too big");
}

function showPhotos(place, photos, name, onTap) {
  const buttons = photos.map((photo, index) => {
    const button = document.createElement("button");
    const image = document.createElement("img");
    button.type = "button";
    image.src = URL.createObjectURL(photo);
    for (const end of ["load", "error"]) {
      image.addEventListener(end, () => URL.revokeObjectURL(image.src));
    }
    image.alt = `${name} ${index + 1}`;
    button.append(image);
    button.addEventListener("click", () => onTap(index, button));
    return button;
  });
  place.replaceChildren(...buttons);
}

function pickPhotos(form, onChange) {
  const photos = [];
  const input = one("[data-pick]", form);
  const problem = one("[data-problem]", form);
  const refresh = () => {
    showPhotos(one("[data-picked]", form), photos, "Quitar foto", (index) => {
      photos.splice(index, 1);
      refresh();
    });
    onChange(photos);
  };
  input?.addEventListener("change", async () => {
    const files = [...input.files];
    input.value = "";
    problem.hidden = true;
    try {
      const smaller = await Promise.all(files.slice(0, MAX_PHOTOS).map(shrink));
      photos.push(...smaller.slice(0, MAX_PHOTOS - photos.length));
    } catch (error) {
      console.warn("Photo not opened", error);
      problem.textContent = "No podemos abrir esa foto. Prueba con otra.";
      problem.hidden = false;
    }
    refresh();
  });
  return photos;
}

function attach(input, photos) {
  const transfer = new DataTransfer();
  photos.forEach((photo) => transfer.items.add(new File([photo], "foto.jpg", { type: "image/jpeg" })));
  input.name = "photos";
  input.files = transfer.files;
}

function wait(button, text) {
  button.disabled = true;
  button.textContent = text;
}

function prepareReading(form) {
  const button = one("button:not([type])", form);
  const photos = pickPhotos(form, (picked) => {
    button.hidden = picked.length === 0;
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    wait(button, "Leyendo las fotos…");
    const { vehicle, name } = form.dataset;
    await tryToKeep({ id: form.elements.form_id.value, vehicle, name, photos });
    attach(one("[data-pick]", form), photos);
    form.submit();
  });
}

/* Form of a new expense */

async function find(id) {
  return stored("readonly", (store) => store.get(id));
}

function prepareSaving(form) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    one("button:not([type])", form).disabled = true;
    const { vehicle, name, title, keep: kind } = form.dataset;
    const { csrf_token: _, form_id: id, ...fields } = Object.fromEntries(new FormData(form));
    const before = await find(id).catch(() => null);
    await tryToKeep({ ...before, id, vehicle, name, title, fields: { ...fields, kind } });
    form.submit();
  });
  // The new kind has other fields, and the server knows which.
  one("[data-now]", form)?.addEventListener("change", () => form.submit());
}

async function showKept(place) {
  const item = await find(place.dataset.photos);
  showPhotos(place, item?.photos ?? [], "Ampliar foto", (_, button) => button.classList.toggle("large"));
}

/* List of what is waiting */

function describe(item) {
  if (item.fields) {
    return `${item.title} · ${item.fields.amount || 0} €`;
  }
  return item.photos.length === 1 ? "1 foto" : `${item.photos.length} fotos`;
}

function send(item) {
  const form = one("[data-send]");
  const values = Object.entries({ ...item.fields, form_id: item.id });
  form.action = form.dataset.send.replace("0", item.vehicle);
  form.append(
    ...values.map(([name, value]) => {
      const input = document.createElement("input");
      Object.assign(input, { type: "hidden", name, value });
      return input;
    }),
  );
  if (!item.fields) {
    const files = document.createElement("input");
    files.type = "file";
    files.multiple = true;
    attach(files, item.photos);
    form.append(files);
  }
  form.submit();
}

function row(template, item) {
  const line = template.content.cloneNode(true);
  const [title, under] = line.querySelectorAll(".what > *");
  const day = new Date(item.at).toLocaleDateString("es", { day: "numeric", month: "short" });
  title.textContent = describe(item);
  under.textContent = `${day} · ${item.name}`;
  one("[data-review]", line)?.addEventListener("click", (event) => {
    wait(event.target, item.fields ? "Abriendo…" : "Leyendo…");
    send(item);
  });
  one("[data-discard]", line).addEventListener("click", async ({ target }) => {
    if (!target.matches(".danger")) {
      target.className = "danger";
      target.textContent = "Sí, descartar";
      return;
    }
    await stored("readwrite", (store) => store.delete(item.id));
    await showPending();
  });
  return line;
}

async function showPending() {
  const section = one("[data-pending]");
  const all = await stored("readonly", (store) => store.getAll());
  const mine = all.filter((item) => item.user === localStorage.getItem("user")).sort((a, b) => a.at - b.at);
  one("ul", section).replaceChildren(...mine.map((item) => row(one("template", section), item)));
  section.hidden = mine.length === 0;
}

async function forgetSaved() {
  const address = new URL(location.href);
  const id = address.searchParams.get("guardado");
  if (id) {
    await stored("readwrite", (store) => store.delete(id));
    address.searchParams.delete("guardado");
    history.replaceState(null, "", address);
  }
}

/* Without coverage */

function rememberVehicles({ vehicles, ids }) {
  const names = JSON.parse(vehicles);
  localStorage.setItem("vehicles", JSON.stringify(JSON.parse(ids).map((id, index) => [id, names[index]])));
}

function today() {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((part) => `${part}`.padStart(2, "0")).join("-");
}

function vehicleChoice([id, name], index) {
  const label = document.createElement("label");
  const input = document.createElement("input");
  Object.assign(input, { type: "radio", name: "vehicle", value: id, defaultChecked: index === 0 });
  label.append(input, name);
  return label;
}

function prepareOffline(form) {
  const vehicles = JSON.parse(localStorage.getItem("vehicles") ?? "[]");
  const { kind } = form.elements;
  const byHand = one("[data-by-hand]", form);
  one("[data-choices]", form).append(...vehicles.map(vehicleChoice));
  form.hidden = vehicles.length === 0;
  const photos = pickPhotos(form, (picked) => {
    byHand.hidden = picked.length > 0;
    form.elements.amount.required = picked.length === 0;
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const { vehicle: id, ...fields } = Object.fromEntries(new FormData(form));
    const item = { id: crypto.randomUUID(), vehicle: id, name: new Map(vehicles).get(Number(id)) };
    const typed = { title: kind.selectedOptions[0].text, fields: { ...fields, day: today(), is_full: "on" } };
    try {
      await keep(photos.length ? { ...item, photos } : { ...item, ...typed });
      location.reload();
    } catch (error) {
      console.warn("The expense is not kept in this phone", error);
      one("[data-not-kept]", form).hidden = false;
    }
  });
}

function prepare(selector, action) {
  const element = one(selector);
  if (element) {
    Promise.resolve(action(element)).catch((error) => console.warn("Not kept in this phone", error));
  }
}

prepare("body", forgetSaved);
prepare("[data-vehicles]", ({ dataset }) => rememberVehicles(dataset));
prepare("[data-read]", prepareReading);
prepare("[data-keep]", prepareSaving);
prepare("[data-photos]", showKept);
prepare("[data-pending]", showPending);
prepare("[data-offline-form]", prepareOffline);
