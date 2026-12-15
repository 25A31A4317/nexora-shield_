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
    return { permission, subscribed: false };
  }

  const cfgRes = await api.get("/api/notifications/push/config");
  if (!cfgRes.data.configured || !cfgRes.data.vapid_public_key) {
    throw new Error("Server Web Push VAPID keys are not configured.");
  }

  const reg = await navigator.serviceWorker.register("/sw.js");
  await navigator.serviceWorker.ready;

  let subscription = await reg.pushManager.getSubscription();
  if (!subscription) {
    subscription = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(cfgRes.data.vapid_public_key),
    });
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
