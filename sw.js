/* 주식 4스타 — offline cache service worker (stale-while-revalidate) */
const CACHE_NAME = "stock-4star-v1";
const CORE_ASSETS = [
  "./",
  "./index.html",
  "./manifest.json",
  "./icons/stock-4star-192.png",
  "./icons/stock-4star-512.png",
  "./icons/stock-4star-maskable-192.png",
  "./icons/stock-4star-maskable-512.png",
  "./icons/stock-4star-180.png",
  "./icons/favicon-64.png",
  "./icons/favicon-32.png",
  "./icons/stock-4star.ico"
];

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(function (cache) { return cache.addAll(CORE_ASSETS); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (keys) {
        return Promise.all(
          keys
            .filter(function (key) { return key !== CACHE_NAME && key.indexOf("stock-4star-") === 0; })
            .map(function (key) { return caches.delete(key); })
        );
      })
      .then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  event.respondWith(
    caches.open(CACHE_NAME).then(function (cache) {
      return cache.match(req, { ignoreSearch: true }).then(function (cached) {
        const network = fetch(req)
          .then(function (res) {
            if (res && res.ok && res.type === "basic") {
              cache.put(req, res.clone());
            }
            return res;
          })
          .catch(function () { return null; });

        if (cached) {
          // stale-while-revalidate: serve cache immediately, refresh in background
          event.waitUntil(network);
          return cached;
        }
        return network.then(function (res) {
          if (res) return res;
          if (req.mode === "navigate") {
            return cache.match("./index.html").then(function (fallback) {
              if (fallback) return fallback;
              return new Response("오프라인 상태입니다. 인터넷 연결 후 다시 열어 주세요.", {
                status: 503,
                headers: { "Content-Type": "text/plain; charset=utf-8" }
              });
            });
          }
          return new Response("", { status: 503, statusText: "Offline" });
        });
      });
    })
  );
});
