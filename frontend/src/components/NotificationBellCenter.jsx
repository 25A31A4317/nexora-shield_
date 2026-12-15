import React, { useEffect, useRef, useState } from "react";
import {
  AlertOctagon,
  AlertTriangle,
  Bell,
  BellRing,
  CheckCheck,
  CheckCircle2,
  ExternalLink,
  Trash2,
  X,
} from "lucide-react";
import { useNotifications } from "../context/NotificationContext";
import { useLanguage } from "../context/LanguageContext";

function colorStyles(warningColor, isRead) {
  if (warningColor === "RED") {
    return {
      card: isRead
        ? "border-red-500/30 bg-red-950/20"
        : "border-red-500/70 bg-red-950/45 shadow-glow-danger",
      badge: "border-red-400/60 bg-red-500/20 text-red-200",
      dot: "bg-red-500",
      iconColor: "text-red-400",
    };
  }
  if (warningColor === "ORANGE") {
    return {
      card: isRead
        ? "border-orange-500/30 bg-orange-950/15"
        : "border-orange-500/60 bg-orange-950/35",
      badge: "border-orange-400/50 bg-orange-500/20 text-orange-200",
      dot: "bg-orange-400",
      iconColor: "text-orange-400",
    };
  }
  return {
    card: isRead
      ? "border-emerald-500/25 bg-emerald-950/10"
      : "border-emerald-500/45 bg-emerald-950/25",
    badge: "border-emerald-400/50 bg-emerald-500/20 text-emerald-200",
    dot: "bg-emerald-400",
    iconColor: "text-emerald-400",
  };
}

export default function NotificationBellCenter() {
  const {
    items,
    unreadCount,
    highRiskUnreadCount,
    activeToast,
    browserPermission,
    pushStatus,
    pushBusy,
    pushError,
    dismissToast,
    enableSystemNotifications,
    disableSystemNotifications,
    markRead,
    markAllRead,
    clearOne,
    clearAll,
    openNotificationAnalysis,
  } = useNotifications();
  const { t } = useLanguage();
  const [open, setOpen] = useState(false);
  const panelRef = useRef(null);

  useEffect(() => {
    const handleOutside = (e) => {
      if (panelRef.current && !panelRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    if (open) {
      document.addEventListener("mousedown", handleOutside);
    }
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [open]);

  const badgeColor =
    highRiskUnreadCount > 0
      ? "bg-red-600 text-white animate-pulse"
      : unreadCount > 0
      ? "bg-orange-500 text-white"
      : "bg-slate-700 text-slate-200";

  const getRiskLabel = (riskLevel) => {
    if (riskLevel === "HIGH_RISK") return t("notifications.highRiskLabel");
    if (riskLevel === "SUSPICIOUS") return t("notifications.suspiciousLabel");
    return t("notifications.lowRiskLabel");
  };

  return (
    <>
      {/* Truecaller-style floating warning card when a newly synced unsafe/suspicious offer arrives */}
      {activeToast && (
        <div
          role="alert"
          className={`fixed bottom-5 right-5 z-50 w-[min(420px,calc(100vw-2rem))] rounded-2xl border-2 p-4 shadow-2xl backdrop-blur-md ${
            activeToast.warning_color === "RED"
              ? "border-red-500 bg-[#2a0910]/95 shadow-glow-danger"
              : "border-orange-500 bg-[#291708]/95"
          }`}
        >
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2.5">
              {activeToast.warning_color === "RED" ? (
                <AlertOctagon className="h-6 w-6 text-red-400 shrink-0" aria-hidden="true" />
              ) : (
                <AlertTriangle className="h-6 w-6 text-orange-400 shrink-0" aria-hidden="true" />
              )}
              <span
                className={`text-xs font-bold uppercase tracking-wide ${
                  activeToast.warning_color === "RED" ? "text-red-200" : "text-orange-200"
                }`}
              >
                {activeToast.warning_color === "RED"
                  ? t("notifications.toastHighTitle")
                  : t("notifications.toastSuspiciousTitle")}
              </span>
            </div>
            <button
              type="button"
              onClick={dismissToast}
              className="text-slate-300 hover:text-white p-0.5"
              aria-label="Close warning"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="mt-2.5 space-y-1">
            <div className="text-sm font-semibold text-white line-clamp-1">
              {activeToast.subject || "(No Subject)"}
            </div>
            <div className="text-xs text-slate-300 truncate">
              {activeToast.sender_name ? `${activeToast.sender_name} ` : ""}
              {activeToast.sender_email ? `<${activeToast.sender_email}>` : ""}
            </div>
            <div className="text-xs text-slate-300">
              {getRiskLabel(activeToast.risk_level)} ({activeToast.risk_score}/100)
            </div>
          </div>

          <div className="mt-3 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => openNotificationAnalysis(activeToast)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-bold text-white ${
                activeToast.warning_color === "RED"
                  ? "bg-red-600 hover:bg-red-500"
                  : "bg-orange-600 hover:bg-orange-500"
              }`}
            >
              <span>{t("notifications.viewAnalysis")}</span>
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      {/* Bell Button + Notification Centre Dropdown */}
      <div className="relative" ref={panelRef}>
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          aria-expanded={open}
          className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-sm font-semibold transition-all ${
            highRiskUnreadCount > 0
              ? "border-red-500/70 bg-red-500/15 text-red-100 hover:bg-red-500/25 shadow-glow-danger"
              : unreadCount > 0
              ? "border-orange-500/50 bg-orange-500/15 text-orange-100 hover:bg-orange-500/25"
              : "border-cyan-500/30 bg-slate-900/90 text-slate-200 hover:border-cyan-400/50"
          }`}
        >
          {highRiskUnreadCount > 0 ? (
            <BellRing className="h-4 w-4 text-red-400" aria-hidden="true" />
          ) : (
            <Bell className="h-4 w-4 text-cyan-300" aria-hidden="true" />
          )}
          <span>{t("notifications.bellLabel")}</span>
          <span className={`inline-flex min-w-[1.35rem] items-center justify-center rounded-full px-1.5 py-0.5 text-xs font-bold ${badgeColor}`}>
            {unreadCount}
          </span>
        </button>

        {open && (
          <div className="absolute right-0 mt-2.5 w-[min(440px,calc(100vw-2rem))] rounded-2xl border border-cyan-500/30 bg-[#0b1324] shadow-2xl z-50 overflow-hidden">
            <div className="px-4 py-3.5 border-b border-slate-800 flex items-center justify-between gap-2 bg-[#080e1c]">
              <div className="flex items-center gap-2">
                <Bell className="h-4 w-4 text-cyan-400" aria-hidden="true" />
                <h2 className="text-sm font-bold text-white">{t("notifications.centreTitle")}</h2>
              </div>
              <div className="flex items-center gap-2">
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={markAllRead}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-xs font-medium text-cyan-200 hover:bg-slate-700"
                  >
                    <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t("notifications.markAllRead")}</span>
                  </button>
                )}
                {items.length > 0 && (
                  <button
                    type="button"
                    onClick={clearAll}
                    className="inline-flex items-center gap-1 rounded-lg border border-red-500/30 bg-red-500/10 px-2.5 py-1 text-xs font-medium text-red-200 hover:bg-red-500/20"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t("notifications.clearAll")}</span>
                  </button>
                )}
              </div>
            </div>

            {/* System Web Push Notification Bar */}
            <div className="px-4 py-2.5 border-b border-slate-800/80 bg-[#0d162b] space-y-1.5">
              {browserPermission === "unsupported" ? (
                <div className="text-xs text-slate-400">{t("notifications.browserUnsupported")}</div>
              ) : browserPermission === "denied" ? (
                <div className="text-xs text-amber-300">{t("notifications.browserDenied")}</div>
              ) : !pushStatus.configured ? (
                <div className="text-xs text-amber-300">{t("notifications.systemPushVapidMissing")}</div>
              ) : pushStatus.subscribed ? (
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs text-emerald-300 font-medium">
                    {t("notifications.browserGranted", { count: pushStatus.active_devices_count || 1 })}
                  </span>
                  <button
                    type="button"
                    onClick={disableSystemNotifications}
                    disabled={pushBusy}
                    className="rounded-lg border border-red-500/40 bg-red-500/10 px-2.5 py-1 text-[11px] font-medium text-red-200 hover:bg-red-500/20 disabled:opacity-50"
                  >
                    {t("notifications.disableSystemBtn")}
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={enableSystemNotifications}
                  disabled={pushBusy}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
                >
                  <BellRing className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t("notifications.enableBrowserBtn")}</span>
                </button>
              )}
              {pushError && <div className="text-xs text-red-300">{pushError}</div>}
              <p className="text-[11px] text-slate-400 leading-snug">{t("notifications.browserNote")}</p>
            </div>

            {/* Notification List */}
            <div className="max-h-[60vh] overflow-y-auto p-3 space-y-2.5">
              {items.length === 0 ? (
                <p className="p-4 text-center text-xs text-slate-400 leading-relaxed">
                  {t("notifications.empty")}
                </p>
              ) : (
                items.map((item) => {
                  const style = colorStyles(item.warning_color, item.is_read);
                  return (
                    <div key={item.id} className={`rounded-xl border p-3.5 space-y-2 transition-colors ${style.card}`}>
                      <div className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setOpen(false);
                            openNotificationAnalysis(item);
                          }}
                          className="text-left flex-1 min-w-0 space-y-1"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className={`inline-block h-2.5 w-2.5 rounded-full ${style.dot}`} aria-hidden="true" />
                            <span className={`rounded-full border px-2 py-0.5 text-[11px] font-bold ${style.badge}`}>
                              {getRiskLabel(item.risk_level)} • {item.risk_score}/100
                            </span>
                            <span className="text-[11px] text-slate-400">
                              {item.is_read ? t("notifications.readBadge") : t("notifications.unreadBadge")}
                            </span>
                          </div>
                          <div className="text-sm font-semibold text-white truncate">
                            {item.subject || "(No Subject)"}
                          </div>
                          <div className="text-xs text-slate-300 truncate">
                            {item.sender_name ? `${item.sender_name} ` : ""}
                            {item.sender_email ? `<${item.sender_email}>` : ""}
                          </div>
                          <div className="text-[11px] text-slate-400">
                            {new Date(item.created_at).toLocaleString()}
                          </div>
                        </button>

                        {item.warning_color === "RED" ? (
                          <AlertOctagon className={`h-5 w-5 shrink-0 ${style.iconColor}`} aria-hidden="true" />
                        ) : item.warning_color === "ORANGE" ? (
                          <AlertTriangle className={`h-5 w-5 shrink-0 ${style.iconColor}`} aria-hidden="true" />
                        ) : (
                          <CheckCircle2 className={`h-5 w-5 shrink-0 ${style.iconColor}`} aria-hidden="true" />
                        )}
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-slate-800/70">
                        <button
                          type="button"
                          onClick={() => {
                            setOpen(false);
                            openNotificationAnalysis(item);
                          }}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-cyan-300 hover:text-cyan-200"
                        >
                          <span>{t("notifications.viewAnalysis")}</span>
                          <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </button>

                        <div className="flex items-center gap-2">
                          {!item.is_read && (
                            <button
                              type="button"
                              onClick={() => markRead(item.id)}
                              className="text-xs font-medium text-slate-300 hover:text-white"
                            >
                              {t("notifications.markRead")}
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => clearOne(item.id)}
                            className="text-xs font-medium text-red-300 hover:text-red-200"
                          >
                            {t("notifications.clear")}
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        )}
      </div>
    </>
  );
}
