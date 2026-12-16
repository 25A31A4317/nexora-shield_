import api from "./api";

function urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; i += 1) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

export function isPushSupported() {
  return (
    typeof window !== "undefined" &&
    "Notification" in window &&
    "serviceWorker" in navigator &&
    "PushManager" in window
  );
}

export async function getActiveBrowserSubscription() {
  if (!isPushSupported()) return null;
  const reg = await navigator.serviceWorker.register("/sw.js");
  await navigator.serviceWorker.ready;
  return reg.pushManager.getSubscription();
}

async function waitForActiveRegistration(timeoutMs = 10000) {
  const reg = await navigator.serviceWorker.register("/sw.js");
  if (reg.active) return reg;
  const ready = await Promise.race([
    navigator.serviceWorker.ready,
    new Promise((_, reject) =>
      setTimeout(
        () => reject(new Error("Service Worker activation timed out. Ensure you are not in Incognito/InPrivate mode and refresh the page.")),
        timeoutMs
      )
    ),
  ]);
  return ready || reg;
}

export async function subscribeBrowserToPush() {
  if (!isPushSupported()) {
    throw new Error("Push notifications are not supported by this browser.");
  }

  if (window.Notification.permission === "denied") {
    throw new Error("Notification permission was denied in browser settings.");
  }

  const permission =
    window.Notification.permission === "granted"
      ? "granted"
      : await window.Notification.requestPermission();

  if (permission !== "granted") {
    throw new Error(
      permission === "denied"
        ? "Notification permission was blocked in browser settings."
        : "Browser notification popup was closed without clicking Allow. Click Allow on the address bar prompt."
    );
  }

  const cfgRes = await api.get("/api/notifications/push/config");
  if (!cfgRes.data.configured || !cfgRes.data.vapid_public_key) {
    throw new Error("Server Web Push VAPID keys are not configured.");
  }

  const reg = await waitForActiveRegistration(10000);
  const appKey = urlBase64ToUint8Array(cfgRes.data.vapid_public_key);

  let subscription = await reg.pushManager.getSubscription();
  if (!subscription) {
    try {
      subscription = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: appKey,
      });
    } catch (subErr) {
      if (subErr?.name === "InvalidStateError") {
        const stale = await reg.pushManager.getSubscription();
        if (stale) await stale.unsubscribe();
        subscription = await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: appKey,
        });
      } else {
        throw subErr;
      }
    }
  }

  const subJson = subscription.toJSON();
  const statusRes = await api.post("/api/notifications/push/subscribe", {
    endpoint: subJson.endpoint,
    keys: {
      p256dh: subJson.keys.p256dh,
      auth: subJson.keys.auth,
    },
  });

  return {
    permission: "granted",
    subscribed: statusRes.data.subscribed,
    active_devices_count: statusRes.data.active_devices_count,
  };
}

export async function unsubscribeBrowserFromPush() {
  let endpoint = null;
  if (isPushSupported()) {
    const reg = await navigator.serviceWorker.getRegistration();
    const existing = reg ? await reg.pushManager.getSubscription() : null;
    if (existing) {
      endpoint = existing.endpoint;
      await existing.unsubscribe();
    }
  }
  const res = await api.post("/api/notifications/push/unsubscribe", { endpoint });
  return res.data;
}
