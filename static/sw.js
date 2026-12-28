"use strict";

// Keeps the empty app in the phone, so that it opens without coverage. The data are kept by the app itself.
const VERSION = new URL(location.href).searchParams.get("v");
const APP = "/app";
const MODULES = [
  "app",
  "catalog",
  "copy",
  "costs",
  "dom",
  "editors",
  "figures",
  "forms",
  "garage",
  "notice",
  "parts",
  "photos",
  "picture",
  "saving",
  "screens",
  "store",
  "sync",
].map((name) => `/static/${name}.js`);
const SCREENS = /^\/($|gastos|estadisticas|vehiculos|apuntar|revisar|diferencias|acerca)/;

async function keepFiles() {
  const cache = await caches.open(VERSION);
  const page = await fetch(APP, { cache: "reload" });
  const files = [...(await page.clone().text()).matchAll(/"(\/static\/[^"]+)"/g)].map((match) => match[1]);
  await cache.put(APP, page);
  await cache.addAll([...new Set([...files, ...MODULES])].map((file) => new Request(file, { cache: "reload" })));
  await self.skipWaiting();
}

async function forgetOldFiles() {
  const names = await caches.keys();
  await Promise.all(names.filter((name) => name !== VERSION).map((name) => caches.delete(name)));
}

const kept = async (file) => (await caches.open(VERSION)).match(file);

async function openPage(request) {
  if (SCREENS.test(new URL(request.url).pathname)) {
    return (await kept(APP)) ?? fetch(request);
  }
  try {
    return await fetch(request);
  } catch (error) {
    console.warn("No coverage", error);
    return (await kept(APP)) ?? Response.error();
  }
}

self.addEventListener("install", (event) => event.waitUntil(keepFiles()));
self.addEventListener("activate", (event) => event.waitUntil(forgetOldFiles()));
self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.mode === "navigate") {
    event.respondWith(openPage(request));
  } else if (new URL(request.url).pathname.startsWith("/static/")) {
    event.respondWith(kept(request).then((file) => file ?? fetch(request)));
  }
});
