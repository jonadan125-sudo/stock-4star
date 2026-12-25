/* 주식 4스타 올인원 — service worker
 * - 캐시 이름 stock-4star-v2 (예전 계산기 단독 버전의 stock-4star-v1 캐시는 activate 때 자동 삭제)
 * - ./data/latest-scan.json : network-first (온라인이면 항상 최신 스캔, 오프라인이면 캐시)
 * - HTML 문서               : network-first (업데이트 즉시 반영, 오프라인이면 캐시된 index.html)
 * - 아이콘 등 정적 자산     : stale-while-revalidate (캐시 먼저 + 뒤에서 갱신)
 */
const CACHE_NAME = "stock-4star-v2";
const CACHE_PREFIX = "stock-4star-";
const SCAN_URL = "./data/latest-scan.json";
const CORE_ASSETS = [
  "./",
  "./index.html",
  "./manifest.json",
  "./data/latest-scan.json",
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
            .filter(function (key) { return key !== CACHE_NAME && key.indexOf(CACHE_PREFIX) === 0; })
            .map(function (key) { return caches.delete(key); })
        );
      })
      .then(function () { return self.clients.claim(); })
  );
});

function isScanData(url) {
  return /\/data\/latest-scan\.json$/.test(url.pathname) || /\/latest-scan\.json$/.test(url.pathname);
}

function isHtmlRequest(req, url) {
  if (req.mode === "navigate") return true;
  var accept = "";
  try { accept = req.headers.get("accept") || ""; } catch (e) {}
  if (accept.indexOf("text/html") >= 0) return true;
  return url.pathname.endsWith("/") || url.pathname.endsWith(".html");
}

/* network-first: 온라인에서 항상 최신을 받고, 실패하면 캐시로 떨어진다 */
function networkFirst(req, fallbackUrl) {
  return caches.open(CACHE_NAME).then(function (cache) {
    return fetch(req.url, { cache: "no-store", credentials: "same-origin" })
      .then(function (res) {
        if (res && res.ok) cache.put(req, res.clone());
        return res;
      })
      .catch(function () {
        return cache.match(req, { ignoreSearch: true }).then(function (cached) {
          if (cached) return cached;
          if (fallbackUrl) {
            return cache.match(fallbackUrl).then(function (fb) {
              if (fb) return fb;
              return offlineResponse(req);
            });
          }
          return offlineResponse(req);
        });
      });
  });
}

function offlineResponse(req) {
  if (req.mode === "navigate") {
    return new Response("오프라인 상태입니다. 인터넷 연결 후 다시 열어 주세요.", {
      status: 503,
      headers: { "Content-Type": "text/plain; charset=utf-8" }
    });
  }
  return new Response("", { status: 503, statusText: "Offline" });
}

/* stale-while-revalidate: 캐시를 바로 주고, 네트워크 응답으로 뒤에서 갱신 */
function staleWhileRevalidate(event) {
  var req = event.request;
  return caches.open(CACHE_NAME).then(function (cache) {
    return cache.match(req, { ignoreSearch: true }).then(function (cached) {
      var network = fetch(req)
        .then(function (res) {
          if (res && res.ok && res.type === "basic") cache.put(req, res.clone());
          return res;
        })
        .catch(function () { return null; });

      if (cached) {
        event.waitUntil(network);
        return cached;
      }
      return network.then(function (res) {
        return res || new Response("", { status: 503, statusText: "Offline" });
      });
    });
  });
}

self.addEventListener("fetch", function (event) {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  if (isScanData(url)) {
    event.respondWith(networkFirst(req, SCAN_URL));
    return;
  }
  if (isHtmlRequest(req, url)) {
    event.respondWith(networkFirst(req, "./index.html"));
    return;
  }
  event.respondWith(staleWhileRevalidate(event));
});
