// Cache-first service worker: after one visit the whole studio runs without a network.
const CACHE = "maskdock-__BUILD__";
const FILES = __FILES__;

async function store(cache, url) {
  const response = await fetch(url, { cache: "reload" });
  if (!response.ok) throw new Error(`precache ${url}: ${response.status}`);
  // Hosts may redirect /page.html to /page; a redirected response cannot answer a navigation, so copy it.
  const body = await response.blob();
  await cache.put(url, new Response(body, { status: 200, headers: response.headers }));
}

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => Promise.all(FILES.map((url) => store(cache, url)))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((names) => Promise.all(names.filter((n) => n.startsWith("maskdock-") && n !== CACHE).map((n) => caches.delete(n))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  let path = url.pathname;
  if (path.endsWith("/index.html")) path = path.slice(0, -"index.html".length);
  if (path.endsWith("/privacy")) path += ".html";
  event.respondWith(caches.open(CACHE)
    .then((cache) => cache.match(url.origin + path, { ignoreSearch: true }))
    .then((hit) => hit || fetch(event.request)));
});
