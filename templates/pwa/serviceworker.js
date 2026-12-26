console.log("SERVICE WORKER LOADED");

const CACHE_NAME = "mudita-v2";
const OFFLINE_URL = "/static/offline.html";
const OFFLINE_IMAGE = "/static/dashboard/images/offline.png";

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll([
        OFFLINE_URL,
        OFFLINE_IMAGE,
        "/static/dashboard/css/bootstrap.min.css",
        "/static/dashboard/css/style.css",
      ]);
    })
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.map((key) => {
          if (key !== CACHE_NAME) {
            return caches.delete(key);
          }
        })
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("push", (event) => {
  let data = {};
  if (event.data) {
    try {
      data = event.data.json();
    } catch (err) {
      data = { body: event.data.text() };
    }
  }

  const title = data.title || "Mudita";
  const options = {
    body: data.body || "",
    icon: data.icon || "/static/dashboard/images/logo.png",
    badge: data.badge || "/static/dashboard/images/logo.png",
    tag: data.tag || undefined,
    renotify: Boolean(data.tag),
    data: { url: data.url || "/worker/" },
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const targetUrl =
    (event.notification.data && event.notification.data.url) || "/worker/";

  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then((clientList) => {
        for (const client of clientList) {
          if (client.url === targetUrl && "focus" in client) {
            return client.focus();
          }
        }
        if (self.clients.openWindow) {
          return self.clients.openWindow(targetUrl);
        }
      })
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);

  if (request.method !== "GET" || url.origin !== self.location.origin) {
    return;
  }

  const STATIC_DESTINATIONS = ["style", "script", "image", "font"];
  const isStaticAsset = STATIC_DESTINATIONS.includes(request.destination);

  // HTML pages, htmx partials and dynamic dashboard data must always come
  // fresh from the network. Cache-first here was why newly created/updated
  // rows only appeared after a manual browser refresh (the htmx-boost
  // navigation is an AJAX GET, not a real navigation request).
  if (request.mode === "navigate" || !isStaticAsset) {
    event.respondWith(
      fetch(request).catch(async () => {
        if (request.mode === "navigate") {
          const cached = await caches.match(request);
          return cached || caches.match(OFFLINE_URL);
        }
        if (request.destination === "image") {
          return caches.match(OFFLINE_IMAGE);
        }
      })
    );
    return;
  }

  // Only static assets (css, js, fonts, images) use cache-first.
  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached;

      return fetch(request)
        .then((response) => {
          if (!response || response.status !== 200) {
            return response;
          }

          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => {
            cache.put(request, clone).catch(() => { });
          });

          return response;
        })
        .catch(async () =>
          request.destination === "image" ? caches.match(OFFLINE_IMAGE) : undefined
        );
    })
  );
});