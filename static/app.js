"use strict";

const MIN_SWIPE = 70;
// These scroll sideways, or need the finger for something else.
const NOT_SWIPED = ".chips, .tabs, input, select, textarea";

const { worker } = document.currentScript.dataset;

addEventListener("load", async () => {
  try {
    await navigator.serviceWorker?.register(worker);
  } catch (error) {
    console.warn("There will be no page without coverage", error);
  }
});

let start = null;
let hasChanges = false;

document.addEventListener("input", () => {
  hasChanges = true;
});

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
  return section?.matches(".add") ? null : (section ?? document.querySelector("header a"));
}

function next() {
  return document.querySelector("nav [aria-current]")?.nextElementSibling;
}
