// The photo of a vehicle: how it is seen, added, changed and removed.

import { newCode } from "./copy.js";
import { h, icon } from "./dom.js";
import { notify } from "./notice.js";
import { openDialog } from "./parts.js";
import { NOT_OPENED, shrink, whyNotSeen } from "./photos.js";
import { complain, vehicleChange } from "./saving.js";
import { keepPhoto } from "./store.js";
import { openPhoto } from "./sync.js";

// The screens are drawn again quite often, and the photos would blink. There is only one for each vehicle.
const addresses = new Map();

function addressOf(code) {
  if (!addresses.has(code)) {
    addresses.set(code, openPhoto(code).then((blob) => URL.createObjectURL(blob)));
  }
  return addresses.get(code);
}

// Without this, the phone would keep in memory the photos that are no longer used.
function forget(code) {
  addresses.get(code)?.then(URL.revokeObjectURL, () => {});
  addresses.delete(code);
}

// Shows the photo of a vehicle, or something else if it cannot be seen.
export function picture({ photo }, alt, instead) {
  const image = h("img.picture", { alt });
  addressOf(photo)
    .then((address) => {
      image.src = address;
    })
    .catch((error) => {
      console.warn("Photo not seen", error);
      // With coverage it may be seen the next time.
      addresses.delete(photo);
      image.replaceWith(instead(error));
    });
  return image;
}

// There is nothing to undo: a photo that no vehicle has is deleted.
async function save(vehicle, actions, photo, notice) {
  try {
    await actions.save([vehicleChange(vehicle, { photo })]);
    await actions.stay(notice);
    forget(vehicle.photo);
  } catch (error) {
    complain(error);
  }
}

async function add(file, vehicle, actions) {
  let blob = null;
  try {
    blob = await shrink(file);
  } catch (error) {
    console.warn("Photo not opened", error);
    notify(NOT_OPENED, { isProblem: true });
    return;
  }
  const code = newCode();
  try {
    await keepPhoto(code, blob);
  } catch (error) {
    complain(error);
    return;
  }
  await save(vehicle, actions, code, "Foto guardada.");
}

// Opens the photos of the phone, which also offer the camera.
export function photoButton(vehicle, actions, name) {
  const change = ({ target }) => {
    const [file] = target.files;
    target.value = "";
    if (file) {
      void add(file, vehicle, actions);
    }
  };
  return h("label.button.secondary", {}, name, h("input.spoken", { type: "file", accept: "image/*", change }));
}

export function banner(vehicle, actions) {
  const remove = () => void save(vehicle, actions, "", "Foto quitada.");
  const open = () =>
    openDialog(
      `Foto de ${vehicle.name}`,
      h(
        "div.fields",
        {},
        photoButton(vehicle, actions, "Elegir otra foto"),
        h("button.danger", { type: "button", click: remove }, "Quitar foto"),
      ),
      "Cerrar",
    );
  const instead = (error) => h("p.card.picture", {}, icon(vehicle.icon, vehicle.color), whyNotSeen(error));
  return h(
    "div.banner",
    {},
    picture(vehicle, `Foto de ${vehicle.name}`, instead),
    h("button", { type: "button", click: open }, "Cambiar foto"),
  );
}
