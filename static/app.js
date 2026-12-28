// The app: shows the screen of each address with the copy of the phone, and keeps it up to date.

import { changeBack, keepMine, keepOther, view } from "./copy.js";
import { costs } from "./costs.js";
import { h, icon, spoken } from "./dom.js";
import { chooseKind, editExpense, newExpense, review } from "./editors.js";
import { editVehicle } from "./garage.js";
import { about, chooseVehicle, conflicts, expenses, home, statistics, vehicle, vehicles } from "./screens.js";
import { hideNotice, notify } from "./notice.js";
import { complain } from "./saving.js";
import { currentUser, forgetAll, forgetPhotos, keepDraft, myDrafts, readCopy, updateCopy } from "./store.js";
import { closeSession, connection, openWithForm, synchronize } from "./sync.js";

const SCREENS = [
  [/^\/$/, home],
  [/^\/gastos$/, expenses],
  [/^\/gastos\/([^/]+)$/, editExpense],
  [/^\/estadisticas$/, statistics],
  [/^\/vehiculos$/, vehicles],
  [/^\/vehiculos\/nuevo$/, editVehicle],
  [/^\/vehiculos\/([^/]+)$/, vehicle],
  [/^\/vehiculos\/([^/]+)\/cambiar$/, editVehicle],
  [/^\/vehiculos\/([^/]+)\/costes$/, costs],
  [/^\/apuntar$/, chooseVehicle],
  [/^\/apuntar\/([^/]+)$/, chooseKind],
  [/^\/apuntar\/([^/]+)\/([^/]+)$/, newExpense],
  [/^\/revisar\/([^/]+)$/, review],
  [/^\/diferencias$/, conflicts],
  [/^\/acerca$/, about],
];
const SECTIONS = [
  ["/", "home", "Inicio"],
  ["/gastos", "expenses", "Gastos"],
  ["/estadisticas", "figures", "Estadísticas"],
  ["/vehiculos", "vehicles", "Vehículos"],
];
const RETRY_MS = 30_000;
const MIN_SWIPE = 70;
// These need the finger for something else.
const NOT_SWIPED = "input, select, textarea, dialog";
const NEEDS_COVERAGE = "Para esto hace falta cobertura. Prueba otra vez cuando la tengas.";
const root = document.getElementById("app");

let copy = null;
let drafts = [];
let isForm = false;
let hasChanges = false;
// Whether what is written in this screen is lost by leaving it.
let isLost = false;
// There is a new version of the app, which starts in the next page that is loaded.
let isOld = false;

/* What the screens can do */

// Returns what undoes the changes.
async function save(changes) {
  const saved = await updateCopy((latest) => changes.map((one) => changeBack(latest, one)));
  copy = saved.copy;
  void exchange();
  return () => save(saved.result);
}

async function settle(conflict, isMine) {
  ({ copy } = await updateCopy((latest) => (isMine ? keepMine : keepOther)(latest, conflict)));
  draw();
  void exchange();
}

async function discard(draft) {
  await forgetPhotos(draft.id);
  await refresh();
  tell("Gasto descartado.", () => keepDraft(draft));
}

async function refresh() {
  [copy, drafts] = await Promise.all([readCopy(), myDrafts()]);
  draw();
}

// The photos of a draft have been read. Whoever is somewhere else by now goes on with what they were doing.
async function learn(id) {
  drafts = await myDrafts();
  if (["/", `/revisar/${id}`].includes(location.pathname)) {
    draw();
  }
}

// Tells what has been done, and maybe offers to undo it.
function tell(notice, action) {
  const undo = async () => {
    try {
      await action();
      await refresh();
      notify("Hemos deshecho el cambio.");
    } catch (error) {
      complain(error);
    }
  };
  notify(notice, { undo: action && undo });
}

function confirm(notice, undo) {
  tell(connection.isReachable ? notice : `${notice} Se enviará cuando haya cobertura.`, undo);
}

async function go(path, notice, undo) {
  drafts = await myDrafts();
  open(path);
  if (notice) {
    confirm(notice, undo);
  }
}

async function stay(notice, undo) {
  await refresh();
  confirm(notice, undo);
}

const actions = { save, settle, discard, refresh, learn, go, stay };

/* Account */

async function withCoverage(action) {
  try {
    await action();
  } catch (error) {
    console.warn("The server does not answer", error);
    notify(NEEDS_COVERAGE);
  }
}

async function leave() {
  await closeSession();
  await forgetAll();
  location.replace("/entrar");
}

function accountMenu({ name, is_admin: isAdmin }) {
  const waiting = copy.changes.length + drafts.length;
  const warning = h("p", { hidden: true }, "Hay cosas sin guardar en el servidor. Si sales ahora, se pierden.");
  const signOut = ({ target }) => {
    if (waiting && warning.hidden) {
      warning.hidden = false;
      target.className = "danger";
      target.textContent = "Salir y perderlo";
    } else {
      void withCoverage(leave);
    }
  };
  const button = (text, click) => h("button.secondary", { type: "button", click }, text);
  return [
    h(
      "button.avatar",
      { type: "button", popovertarget: "account" },
      h("span", { "aria-hidden": "true" }, name[0].toUpperCase()),
      spoken("Tu cuenta"),
    ),
    h(
      "div.card.menu",
      { id: "account", popover: true },
      h("b", {}, name),
      h("a.button.secondary", { href: "/contrasena" }, "Cambiar contraseña"),
      isAdmin && button("Crear una invitación", () => withCoverage(() => openWithForm("/invitar"))),
      h("a.button.secondary", { href: "/privacidad" }, "Qué guarda la app"),
      h("a.button.secondary", { href: "/acerca" }, "Acerca de"),
      warning,
      button("Salir", signOut),
    ),
  ];
}

/* Drawing */

function unsentIcon() {
  if (connection.isReachable && !connection.hasPhotos) {
    return null;
  }
  if (connection.isReachable) {
    const tap = () => notify("Faltan fotos por enviar. Lo volvemos a intentar solos: no salgas de tu cuenta todavía.");
    return h("button.tool.unsent", { type: "button", click: tap }, icon("unsent"), spoken("Fotos por enviar"));
  }
  const count = copy.changes.length;
  const some = count === 1 ? "Hay 1 cambio esperando." : `Hay ${count} cambios esperando.`;
  const text = `Sin cobertura. Puedes seguir usando la app: lo que cambies se envía solo después. ${count ? some : ""}`;
  const tap = () => notify(text.trim());
  return h("button.tool.unsent", { type: "button", click: tap }, icon("unsent"), spoken("Sin cobertura"));
}

function bar(section) {
  const tabs = SECTIONS.map(([href, art, name]) =>
    h("a", { href, "aria-current": href === section && "page" }, icon(art), h("span", {}, name)),
  );
  const add = h("a.add", { href: "/apuntar" }, h("i", {}, icon("add")), h("span", {}, "Apuntar", spoken(" un gasto")));
  return h("nav", { "aria-label": "Secciones" }, add, tabs);
}

function sectionPage({ title, section, body }) {
  const isHome = section === "/";
  return [
    h(
      "main.section",
      {},
      h(
        "div.top",
        {},
        isHome && h("img", { src: root.dataset.logo, alt: "", width: 40, height: 40 }),
        h("h1", {}, title),
        unsentIcon(),
        isHome && accountMenu(copy.user),
      ),
      body,
    ),
    bar(section),
  ];
}

function sheetPage({ title, back, edit, close, tab, body }) {
  return [
    h(
      "header",
      {},
      h("a.tool", { href: back }, icon("back"), spoken("Volver")),
      h("h1", {}, title),
      unsentIcon(),
      edit && h("a.tool", { href: edit }, icon("pencil"), spoken("Cambiar los datos del vehículo")),
      close && h("a.tool", { href: close }, icon("close"), spoken("Cerrar")),
    ),
    h("main.sheet", {}, body),
    tab && bar(tab),
  ];
}

const missing = () => ({
  title: "Esto ya no está",
  back: "/",
  body: h("p", {}, "Puede que lo hayas borrado. Vuelve al inicio y búscalo otra vez."),
});

function screenOf({ pathname, searchParams }) {
  const found = SCREENS.find(([pattern]) => pattern.test(pathname));
  if (!found) {
    return { title: "Hace falta cobertura", back: "/", body: h("p", {}, NEEDS_COVERAGE) };
  }
  const [pattern, screen] = found;
  const params = pattern.exec(pathname).slice(1);
  return screen({ ...view(copy), copy, drafts, params, query: searchParams, actions }) ?? missing();
}

function draw(isNew = false) {
  const screen = screenOf(new URL(location.href));
  if (screen.goTo) {
    history.replaceState(null, "", screen.goTo);
    draw(isNew);
    return;
  }
  isForm = Boolean(screen.isForm);
  isLost = Boolean(screen.isLost);
  hasChanges = false;
  document.title = screen.title;
  const page = screen.section ? sectionPage(screen) : sheetPage(screen);
  const height = root.querySelector("main").scrollTop;
  root.replaceChildren(...page.filter(Boolean));
  // What arrives from the server does not lose the place of whoever is reading.
  root.querySelector("main").scrollTop = isNew ? 0 : height;
}

function show() {
  hideNotice();
  if (document.startViewTransition) {
    // Another one that starts before this one ends takes its place, and the screen is drawn anyway.
    document.startViewTransition(() => draw(true)).ready.catch((error) => console.debug("Without animation", error));
  } else {
    draw(true);
  }
}

function open(path, isReplacing = false) {
  if (isOld) {
    location.assign(path);
    return;
  }
  history[isReplacing ? "replaceState" : "pushState"](null, "", path);
  if (isReplacing) {
    draw();
    return;
  }
  show();
  scrollTo(0, 0);
}

/* Keeping it up to date */

const isWriting = () =>
  isForm || Boolean(document.querySelector("dialog") ?? document.activeElement?.matches("input, textarea, select"));

const isLike = (before) =>
  before.isReachable === connection.isReachable && before.hasPhotos === connection.hasPhotos;

async function exchange() {
  const before = { ...connection };
  const hasNews = await synchronize();
  if (hasNews) {
    copy = await readCopy();
  }
  // Nothing moves under the fingers of whoever is writing.
  if (copy && (hasNews || !isLike(before)) && !isWriting()) {
    draw();
  }
}

function comeBack() {
  if (document.visibilityState === "visible") {
    void exchange();
  }
}

function lose() {
  connection.isReachable = false;
  if (copy && !isWriting()) {
    draw();
  }
}

/* Touching */

function askBefore(path) {
  const shut = () => dialog.close();
  const dialog = h(
    "dialog",
    { "aria-labelledby": "leaving", close: () => dialog.remove() },
    h(
      "div.fields",
      {},
      h("h2", { id: "leaving" }, "¿Salir sin guardar?"),
      h("p", {}, "Perderás lo que has escrito."),
      h("button", { type: "button", click: shut }, "Seguir escribiendo"),
      h("a.button.secondary", { href: path }, "Salir sin guardar"),
    ),
  );
  document.querySelector("main").append(dialog);
  dialog.showModal();
}

document.addEventListener("click", (event) => {
  const link = event.target.closest("a[href]");
  const isOther = event.ctrlKey || event.metaKey || event.shiftKey;
  if (!link || isOther || !SCREENS.some(([pattern]) => pattern.test(link.pathname))) {
    return;
  }
  event.preventDefault();
  const path = link.getAttribute("href");
  if (isLost && hasChanges && !link.closest("dialog")) {
    askBefore(path);
    return;
  }
  open(path, "replace" in link.dataset);
});

document.addEventListener("input", ({ target }) => {
  // What is written in a small window goes away when it is closed.
  hasChanges ||= !target.closest("dialog");
});

let start = null;

document.addEventListener(
  "touchstart",
  (event) => {
    const isOne = event.touches.length === 1 && !event.target.closest(NOT_SWIPED);
    start = isOne ? event.touches[0] : null;
  },
  { passive: true },
);

document.addEventListener("touchend", (event) => {
  if (!start) {
    return;
  }
  const end = event.changedTouches[0];
  const across = end.clientX - start.clientX;
  const isSwipe = Math.abs(across) > MIN_SWIPE && Math.abs(across) > 2 * Math.abs(end.clientY - start.clientY);
  // A swipe is easy to make by mistake, so it never throws away what has been written.
  if (isSwipe && !hasChanges) {
    (across > 0 ? previous() : next())?.click();
  }
});

function previous() {
  const section = document.querySelector("nav [aria-current]")?.previousElementSibling;
  return document.querySelector("header a") ?? (section?.matches(".add") ? null : section);
}

function next() {
  return document.querySelector("header") ? null : document.querySelector("nav [aria-current]")?.nextElementSibling;
}

/* Start */

function explainStart(text) {
  root.replaceChildren(
    h("main.plain", {}, h("h1", {}, "No podemos abrir la app"), h("p", {}, text), h("a.button", { href: "" }, "Probar otra vez")),
  );
}

async function begin() {
  navigator.serviceWorker?.addEventListener("controllerchange", () => {
    isOld = true;
  });
  // Without this, some browsers delete what is kept when they need room.
  void navigator.storage?.persist?.();
  if (currentUser()) {
    [copy, drafts] = await Promise.all([readCopy(), myDrafts()]);
  }
  if (copy) {
    draw();
  }
  const isFirst = !copy;
  await exchange();
  if (isFirst && copy) {
    drafts = await myDrafts();
    draw();
  } else if (!copy) {
    explainStart("La primera vez hace falta cobertura. Comprueba tu conexión y prueba otra vez.");
  }
  addEventListener("popstate", show);
  addEventListener("online", exchange);
  addEventListener("offline", lose);
  document.addEventListener("visibilitychange", comeBack);
  setInterval(() => (!connection.isReachable || connection.hasPhotos) && comeBack(), RETRY_MS);
}

try {
  await begin();
} catch (error) {
  console.warn("The app does not start", error);
  explainStart("Este navegador no nos deja guardar datos. Sal del modo privado y prueba otra vez.");
}
