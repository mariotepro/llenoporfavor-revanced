"use strict";

// Without coverage, the app explains it instead of showing the error of the browser.
const CACHE = "offline";
const OFFLINE_PAGE = "/sin-cobertura";
const FILES = [OFFLINE_PAGE, "/static/style.css", "/static/app.js", "/static/pending.js", "/static/logo.svg"];

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(FILES)));
});

self.addEventListener("fetch", (event) => {
  event.respondWith(fetch(event.request).catch(() => kept(event.request)));
});

async function kept(request) {
  const found = await caches.match(request.mode === "navigate" ? OFFLINE_PAGE : request, { ignoreSearch: true });
  return found ?? Response.error();
}
