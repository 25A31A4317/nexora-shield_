const CACHE_NAME = "nexora-shell-v3";
const SHELL_ASSETS = [
  "/offline.html",
  "/manifest.webmanifest",
  "/icons/nexora-icon.svg",
  "/icons/nexora-risk-red.png",
  "/icons/nexora-risk-orange.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // Never cache API calls, OAuth callbacks, auth tokens, or private email/alert data
  if (url.pathname.startsWith("/api/") || request.method !== "GET") {
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request).catch(() => caches.match("/offline.html"))
    );
    return;
  }

  if (SHELL_ASSETS.includes(url.pathname)) {
    event.respondWith(
      caches.match(request).then((cached) => cached || fetch(request))
    );
  }
});

// Real Background Web Push Handler (works even when NEXORA tab is closed)
self.addEventListener("push", (event) => {
  let payload = {
    title: "NEXORA – SECURITY WARNING",
    body: "A recruitment risk alert was detected. Click to view full analysis.",
    risk_level: "HIGH_RISK",
    url: "/alerts-safety",
    tag: "nexora-security-warning",
  };

  if (event.data) {
    try {
      const parsed = event.data.json();
      payload = { ...payload, ...parsed };
    } catch {
      payload.body = event.data.text() || payload.body;
    }
  }

  const isHighRisk = payload.warning_color === "RED" || payload.risk_level === "HIGH_RISK";
  const isSuspicious = payload.warning_color === "ORANGE" || payload.risk_level === "SUSPICIOUS";
  const riskIcon =
    payload.icon ||
    (isHighRisk
      ? "/icons/nexora-risk-red.png"
      : isSuspicious
      ? "/icons/nexora-risk-orange.png"
      : "/icons/nexora-icon-192.png");

  const options = {
    body: payload.body,
    icon: riskIcon,
    badge: "/icons/nexora-icon-192.png",
    tag: payload.tag || `nexora-alert-${payload.alert_id || "general"}`,
    renotify: true,
    requireInteraction: isHighRisk,
    vibrate: isHighRisk ? [250, 100, 250, 100, 350] : [180, 80, 180],
    data: {
      url: payload.url || "/alerts-safety",
      alert_id: payload.alert_id || null,
    },
  };

  event.waitUntil(self.registration.showNotification(payload.title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const relativePath = (event.notification.data && event.notification.data.url) || "/alerts-safety";
  const targetUrl = new URL(relativePath, self.location.origin).href;

  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clientList) => {
      for (const client of clientList) {
        if ("focus" in client) {
          if ("navigate" in client) {
            return client.navigate(targetUrl).then((c) => (c ? c.focus() : client.focus()));
          }
          return client.focus();
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow(targetUrl);
      }
      return null;
    })
  );
});
