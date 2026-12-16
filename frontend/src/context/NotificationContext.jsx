import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../services/api";
import {
  isPushSupported,
  subscribeBrowserToPush,
  unsubscribeBrowserFromPush,
} from "../services/pushService";
import { useAuth } from "./AuthContext";
import { useLanguage } from "./LanguageContext";

const NotificationContext = createContext(null);

export function NotificationProvider({ children }) {
  const { user } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();

  const [items, setItems] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [highRiskUnreadCount, setHighRiskUnreadCount] = useState(0);
  const [activeToast, setActiveToast] = useState(null);
  const [browserPermission, setBrowserPermission] = useState(() =>
    isPushSupported() ? window.Notification.permission : "unsupported"
  );
  const [pushStatus, setPushStatus] = useState({
    configured: false,
    subscribed: false,
    active_devices_count: 0,
  });
  const [pushBusy, setPushBusy] = useState(false);
  const [pushError, setPushError] = useState("");

  const seenIdsRef = useRef(new Set());
  const initializedRef = useRef(false);

  const refreshPushStatus = useCallback(async () => {
    if (!user || user.role !== "student" || !user.profile_completed) return;
    try {
      const res = await api.get("/api/notifications/push/status");
      setPushStatus(res.data);
    } catch {
      // Ignore transient status error
    }
  }, [user]);

  const triggerForegroundFallbackNotification = useCallback(
    async (item) => {
      // If real Web Push is subscribed, Service Worker push event already displays the OS notification
      if (pushStatus.subscribed) return;
      if (typeof window === "undefined" || !("Notification" in window)) return;
      if (window.Notification.permission !== "granted") return;

      const isHigh = item.risk_level === "HIGH_RISK";
      const baseTitle = isHigh
        ? t("notifications.toastHighTitle")
        : t("notifications.toastSuspiciousTitle");
      const scoreSuffix =
        typeof item.risk_score === "number" ? ` (${item.risk_score}/100)` : "";
      const title = `${isHigh ? "\ud83d\udd34" : "\ud83d\udfe0"} ${baseTitle}${scoreSuffix}`;
      const iconPath = isHigh
        ? "/icons/nexora-risk-red.png"
        : "/icons/nexora-risk-orange.png";
      const body = isHigh
        ? t("notifications.browserWarningBody")
        : t("notifications.browserSuspiciousBody");
      const targetUrl = `/alerts/${item.alert_id}`;

      try {
        if ("serviceWorker" in navigator) {
          const reg = await navigator.serviceWorker.getRegistration();
          if (reg && reg.showNotification) {
            await reg.showNotification(title, {
              body,
              icon: iconPath,
              badge: "/icons/nexora-icon-192.png",
              tag: `nexora-alert-${item.alert_id}`,
              data: { url: targetUrl },
            });
            return;
          }
        }
        const n = new window.Notification(title, {
          body,
          icon: iconPath,
          tag: `nexora-alert-${item.alert_id}`,
        });
        n.onclick = () => {
          window.focus();
          navigate(targetUrl);
          n.close();
        };
      } catch {
        // Ignore restricted notification context
      }
    },
    [navigate, pushStatus.subscribed, t]
  );

  const refreshNotifications = useCallback(async () => {
    if (!user || user.role !== "student" || !user.profile_completed) {
      return;
    }
    try {
      const res = await api.get("/api/notifications");
      const nextItems = res.data.items || [];
      setItems(nextItems);
      setUnreadCount(res.data.unread_count || 0);
      setHighRiskUnreadCount(res.data.high_risk_unread_count || 0);

      if (!initializedRef.current) {
        nextItems.forEach((it) => seenIdsRef.current.add(it.id));
        initializedRef.current = true;
        return;
      }

      const newlyArrived = nextItems.filter((it) => !seenIdsRef.current.has(it.id));
      newlyArrived.forEach((it) => seenIdsRef.current.add(it.id));

      const urgent = newlyArrived.find((it) => !it.is_read && it.risk_level !== "LOW_RISK");
      if (urgent) {
        setActiveToast(urgent);
        triggerForegroundFallbackNotification(urgent);
      }
    } catch {
      // Ignore transient poll errors
    }
  }, [triggerForegroundFallbackNotification, user]);

  useEffect(() => {
    if (!user || user.role !== "student" || !user.profile_completed) {
      setItems([]);
      setUnreadCount(0);
      setHighRiskUnreadCount(0);
      setActiveToast(null);
      setPushStatus({ configured: false, subscribed: false, active_devices_count: 0 });
      seenIdsRef.current = new Set();
      initializedRef.current = false;
      return;
    }

    refreshPushStatus();
    refreshNotifications();
    const timer = setInterval(refreshNotifications, 15000);
    return () => clearInterval(timer);
  }, [refreshNotifications, refreshPushStatus, user]);

  const enableSystemNotifications = async () => {
    setPushError("");
    if (!isPushSupported()) {
      setBrowserPermission("unsupported");
      return;
    }
    // Never repeatedly ask if user already denied in browser settings
    if (window.Notification.permission === "denied") {
      setBrowserPermission("denied");
      return;
    }

    setPushBusy(true);
    try {
      const result = await subscribeBrowserToPush();
      setBrowserPermission(result.permission || window.Notification.permission);
      if (result.subscribed) {
        setPushStatus({
          configured: true,
          subscribed: true,
          active_devices_count: result.active_devices_count || 1,
        });
      } else {
        setPushError("Could not register push subscription on server. Please try again.");
      }
    } catch (err) {
      setBrowserPermission(window.Notification.permission);
      setPushError(err.response?.data?.detail || err.message || "Failed to enable system notifications.");
    } finally {
      setPushBusy(false);
    }
  };

  const disableSystemNotifications = async () => {
    setPushError("");
    setPushBusy(true);
    try {
      const status = await unsubscribeBrowserFromPush();
      setPushStatus(status);
    } catch (err) {
      setPushError(err.response?.data?.detail || err.message || "Failed to disable system notifications.");
    } finally {
      setPushBusy(false);
    }
  };

  const markRead = async (notificationId) => {
    await api.post(`/api/notifications/${notificationId}/read`);
    setItems((prev) => {
      const updated = prev.map((it) => (it.id === notificationId ? { ...it, is_read: true } : it));
      setUnreadCount(updated.filter((it) => !it.is_read).length);
      setHighRiskUnreadCount(updated.filter((it) => !it.is_read && it.risk_level === "HIGH_RISK").length);
      return updated;
    });
    if (activeToast?.id === notificationId) {
      setActiveToast(null);
    }
  };

  const markAllRead = async () => {
    await api.post("/api/notifications/read-all");
    setItems((prev) => prev.map((it) => ({ ...it, is_read: true })));
    setUnreadCount(0);
    setHighRiskUnreadCount(0);
    setActiveToast(null);
  };

  const clearOne = async (notificationId) => {
    await api.delete(`/api/notifications/${notificationId}`);
    setItems((prev) => {
      const updated = prev.filter((it) => it.id !== notificationId);
      setUnreadCount(updated.filter((it) => !it.is_read).length);
      setHighRiskUnreadCount(updated.filter((it) => !it.is_read && it.risk_level === "HIGH_RISK").length);
      return updated;
    });
    if (activeToast?.id === notificationId) {
      setActiveToast(null);
    }
  };

  const clearAll = async () => {
    await api.delete("/api/notifications");
    setItems([]);
    setUnreadCount(0);
    setHighRiskUnreadCount(0);
    setActiveToast(null);
  };

  const openNotificationAnalysis = async (item) => {
    if (!item.is_read) {
      try {
        await markRead(item.id);
      } catch {
        // Proceed even if markRead fails
      }
    } else if (activeToast?.id === item.id) {
      setActiveToast(null);
    }
    navigate(`/alerts/${item.alert_id}`);
  };

  return (
    <NotificationContext.Provider
      value={{
        items,
        unreadCount,
        highRiskUnreadCount,
        activeToast,
        browserPermission,
        pushStatus,
        pushBusy,
        pushError,
        dismissToast: () => setActiveToast(null),
        enableSystemNotifications,
        disableSystemNotifications,
        refreshPushStatus,
        refreshNotifications,
        markRead,
        markAllRead,
        clearOne,
        clearAll,
        openNotificationAnalysis,
      }}
    >
      {children}
    </NotificationContext.Provider>
  );
}

export function useNotifications() {
  return useContext(NotificationContext);
}
