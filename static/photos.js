// Photos of the receipts: how they are chosen, made smaller and shown.

import { catalog } from "./catalog.js";
import { h } from "./dom.js";

const SIDE = 1800;
const QUALITIES = [0.8, 0.6, 0.4, 0.2];
// Together they have to fit in what the server accepts.
const MAX_BYTES = 550 * 1024;

async function shrink(file) {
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

function thumbnail(photo, name, onTap) {
  const image = h("img", { alt: name, src: URL.createObjectURL(photo) });
  for (const end of ["load", "error"]) {
    image.addEventListener(end, () => URL.revokeObjectURL(image.src));
  }
  return h("button", { type: "button", click: onTap }, image);
}

// Shows the photos, which grow when they are touched.
export function gallery(photos) {
  const enlarge = ({ currentTarget }) => currentTarget.classList.toggle("large");
  return h("div.photos", {}, photos.map((photo, index) => thumbnail(photo, `Ampliar foto ${index + 1}`, enlarge)));
}

// Lets the person choose photos. Tells which ones there are each time they change.
export function picker(onChange) {
  const photos = [];
  const chosen = h("div.photos");
  const problem = h("p.problem", { role: "alert", hidden: true });
  const remove = (index) => {
    photos.splice(index, 1);
    refresh();
  };
  const refresh = () => {
    chosen.replaceChildren(...photos.map((photo, i) => thumbnail(photo, `Quitar foto ${i + 1}`, () => remove(i))));
    onChange(photos);
  };
  const add = async ({ target }) => {
    const files = [...target.files];
    target.value = "";
    problem.hidden = true;
    try {
      const smaller = await Promise.all(files.slice(0, catalog.photos).map(shrink));
      photos.push(...smaller.slice(0, catalog.photos - photos.length));
    } catch (error) {
      console.warn("Photo not opened", error);
      problem.textContent = "No podemos abrir esa foto. Prueba con otra.";
      problem.hidden = false;
    }
    refresh();
  };
  const input = h("input.spoken", { type: "file", accept: "image/*", multiple: true, change: add });
  return [h("label.button", {}, "Hacer o elegir fotos", input), chosen, problem];
}
