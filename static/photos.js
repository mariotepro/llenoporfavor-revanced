// Photos of the receipts: how they are chosen, made smaller and shown.

import { catalog } from "./catalog.js";
import { newCode } from "./copy.js";
import { h, icon } from "./dom.js";
import { notify } from "./notice.js";

const SIDE = 1800;
const QUALITIES = [0.8, 0.6, 0.4, 0.2];
// Together they have to fit in what the server accepts.
const MAX_BYTES = 550 * 1024;
export const NOT_OPENED = "No podemos abrir esa foto. Prueba con otra.";
const NEEDS_COVERAGE = "Hace falta cobertura para verla";
const LOST = "Esta foto no se ha guardado bien. Quítala y vuelve a añadirla.";

// Returns a photo that the server accepts.
export async function shrink(file) {
  const image = await createImageBitmap(file);
  const scale = Math.min(1, SIDE / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  // Drawing it again also leaves out where it was taken.
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  for (const quality of QUALITIES) {
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
    if (blob.size <= MAX_BYTES) {
      return blob;
    }
  }
  throw new Error("The photo is too big");
}

export const whyNotSeen = (error) => (error.status === 404 ? LOST : NEEDS_COVERAGE);

// Shows a photo, which may take a while to arrive, and grows when it is touched.
function thumbnail(photo, number) {
  const image = h("img", { alt: `Ampliar foto ${number}` });
  for (const end of ["load", "error"]) {
    image.addEventListener(end, () => URL.revokeObjectURL(image.src));
  }
  const enlarge = ({ currentTarget }) => currentTarget.classList.toggle("large");
  const button = h("button", { type: "button", click: enlarge }, image);
  Promise.resolve(photo)
    .then((blob) => {
      image.src = URL.createObjectURL(blob);
    })
    .catch((error) => {
      console.warn("Photo not seen", error);
      button.replaceWith(h("small", {}, whyNotSeen(error)));
    });
  return button;
}

export const gallery = (photos) => h("div.photos", {}, photos.map((photo, index) => thumbnail(photo, index + 1)));

// Lets the person add photos and remove them. Each one has its code, and the list is always up to date.
// Making them smaller takes a moment, so whoever uses the list has to wait until it is ready.
export function picker({ saved = [], onChange = () => {} }) {
  const photos = [...saved];
  let adding = Promise.resolve();
  const chosen = h("div.photos");
  const remove = (photo) => {
    photos.splice(photos.indexOf(photo), 1);
    refresh();
    onChange(photos);
  };
  const show = (photo, index) =>
    h(
      "figure",
      {},
      thumbnail(photo.blob, index + 1),
      h(
        "button.secondary",
        { type: "button", "aria-label": `Quitar foto ${index + 1}`, click: () => remove(photo) },
        "Quitar",
      ),
    );
  const refresh = () => {
    chosen.replaceChildren(...photos.map((photo, index) => show(photo, index)));
    sources.hidden = photos.length >= catalog.photos;
  };
  const add = async (files) => {
    try {
      const smaller = await Promise.all(files.slice(0, catalog.photos).map(shrink));
      const added = smaller.map((blob) => ({ code: newCode(), blob, isNew: true }));
      photos.push(...added.slice(0, catalog.photos - photos.length));
      refresh();
      onChange(photos);
    } catch (error) {
      console.warn("Photo not opened", error);
      notify(NOT_OPENED, { isProblem: true });
    }
  };
  const choose = ({ target }) => {
    const files = [...target.files];
    target.value = "";
    adding = adding.then(() => add(files));
  };
  const source = (drawing, name, attributes) =>
    h("label.button.secondary", {}, icon(drawing), name, h("input.spoken", { type: "file", accept: "image/*", change: choose, ...attributes }));
  const sources = h(
    "div.pair.sources",
    {},
    // With "capture" the phone opens the camera at once.
    source("camera", "Hacer foto", { capture: "environment" }),
    source("gallery", "Abrir galería", { multiple: true }),
  );
  refresh();
  return { photos, ready: () => adding, fields: [chosen, sources] };
}
