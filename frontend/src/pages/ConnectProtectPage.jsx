import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  CheckCircle2,
  Link2,
  Mail,
  PauseCircle,
  PlayCircle,
  RefreshCw,
  ShieldAlert,
  Smartphone,
  Unlink,
} from "lucide-react";
import api from "../services/api";
import { useLanguage } from "../context/LanguageContext";
import { useNotifications } from "../context/NotificationContext";

export default function ConnectProtectPage() {
  const { t } = useLanguage();
  const { refreshNotifications } = useNotifications();
  const [searchParams, setSearchParams] = useSearchParams();
  const [statusData, setStatusData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");

  const loadStatus = useCallback(async () => {
    try {
      const res = await api.get("/api/gmail/status");
      setStatusData(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || t("connect.errLoadStatus"));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    const gmailParam = searchParams.get("gmail");
    const reasonParam = searchParams.get("reason");
    if (gmailParam === "connected") {
      setFeedback(t("connect.msgConnected"));
      setSearchParams({}, { replace: true });
    } else if (gmailParam === "error") {
      setError(t("connect.errOauth", { reason: reasonParam || t("connect.unknownError") }));
      setSearchParams({}, { replace: true });
    }
    loadStatus();
    const timer = setInterval(loadStatus, 15000);
    return () => clearInterval(timer);
  }, [loadStatus, searchParams, setSearchParams, t]);

  const handleConnectGmail = async () => {
    setError("");
    setFeedback("");
    try {
      const res = await api.get("/api/gmail/connect-url");
      window.location.href = res.data.auth_url;
    } catch (err) {
      setError(err.response?.data?.detail || t("connect.errInitOauth"));
    }
  };

  const handleToggleScanner = async () => {
    if (!statusData) return;
    setError("");
    setFeedback("");
    try {
      await api.post("/api/gmail/toggle", { enabled: !statusData.scanner_enabled });
      await loadStatus();
    } catch (err) {
      setError(err.response?.data?.detail || t("connect.errToggle"));
    }
  };

  const handleSyncNow = async () => {
    setError("");
    setFeedback("");
    setSyncing(true);
    try {
      const res = await api.post("/api/gmail/sync");
      setFeedback(t("connect.msgSynced", { count: res.data.new_alerts }));
      await loadStatus();
      await refreshNotifications();
    } catch (err) {
      setError(err.response?.data?.detail || t("connect.errSync"));
    } finally {
      setSyncing(false);
    }
  };

  const handleDisconnect = async () => {
    setError("");
    setFeedback("");
    try {
      await api.post("/api/gmail/disconnect");
      setFeedback(t("connect.msgDisconnected"));
      await loadStatus();
    } catch (err) {
      setError(err.response?.data?.detail || t("connect.errDisconnect"));
    }
  };

  const statusColor =
    statusData?.status === "active"
      ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
      : statusData?.status === "permission_required" || statusData?.status === "setup_required"
      ? "border-orange-500/40 bg-orange-500/15 text-orange-300"
      : "border-slate-600 bg-slate-800/80 text-slate-300";

  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <div className="flex items-center gap-3">
          <Link2 className="h-7 w-7 text-cyan-400" aria-hidden="true" />
          <h1 className="text-3xl font-bold text-white">{t("connect.title")}</h1>
        </div>
        <p className="text-base text-slate-400">{t("connect.subtitle")}</p>
      </header>

      {feedback && (
        <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-4 text-sm text-emerald-200 flex items-center gap-2.5">
          <CheckCircle2 className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span>{feedback}</span>
        </div>
      )}

      {error && (
        <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200 flex items-center gap-2.5">
          <ShieldAlert className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {/* Main Gmail Protection Panel */}
      <section className="glass-panel rounded-2xl p-6 sm:p-8 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Mail className="h-6 w-6 text-cyan-400" aria-hidden="true" />
            <h2 className="text-xl font-semibold text-white">{t("connect.gmailCardTitle")}</h2>
          </div>
          {statusData && (
            <span className={`rounded-full border px-3.5 py-1 text-sm font-semibold ${statusColor}`}>
              {t(`statuses.${statusData.status}`)}
            </span>
          )}
        </div>

        {loading ? (
          <p className="text-slate-400">{t("connect.loadingStatus")}</p>
        ) : (
          <>
            {!statusData?.oauth_configured && (
              <div className="rounded-xl border border-orange-500/40 bg-orange-500/10 p-5 space-y-2">
                <h3 className="text-base font-semibold text-orange-200">{t("connect.setupRequiredTitle")}</h3>
                <p className="text-sm text-slate-200 leading-relaxed">{t("connect.setupRequiredDesc")}</p>
              </div>
            )}

            {statusData?.last_error && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
                {statusData.last_error}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 rounded-xl border border-slate-800 bg-[#080e1d] p-5 text-sm">
              <div>
                <div className="text-slate-400">{t("connect.connectedAsLabel")}</div>
                <div className="mt-1 font-semibold text-white">
                  {statusData?.gmail_address || t("statuses.not_connected")}
                </div>
              </div>
              <div>
                <div className="text-slate-400">{t("connect.lastScanLabel")}</div>
                <div className="mt-1 font-semibold text-white">
                  {statusData?.last_successful_scan_at
                    ? new Date(statusData.last_successful_scan_at).toLocaleString()
                    : t("dashboard.neverScanned")}
                </div>
              </div>
              <div className="sm:col-span-2">
                <div className="text-slate-400">{t("connect.pubSubLabel")}</div>
                <div className="mt-1 font-medium text-cyan-200">
                  {statusData?.pubsub_configured ? t("connect.pubSubEnabled") : t("connect.pubSubFallback")}
                </div>
              </div>
            </div>

            <p className="text-sm text-slate-400 leading-relaxed">{t("connect.privacyNote")}</p>

            {/* Controls */}
            <div className="flex flex-wrap items-center gap-3 pt-2">
              {(!statusData?.connected || statusData?.status === "permission_required") && (
                <button
                  type="button"
                  onClick={handleConnectGmail}
                  disabled={!statusData?.oauth_configured}
                  className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 py-3 text-base font-semibold text-white hover:from-blue-500 hover:to-cyan-400 disabled:opacity-50"
                >
                  <Mail className="h-5 w-5" aria-hidden="true" />
                  <span>
                    {statusData?.status === "permission_required"
                      ? t("connect.reconnectGmailBtn")
                      : t("connect.connectGmailBtn")}
                  </span>
                </button>
              )}

              {statusData?.connected && statusData?.status !== "permission_required" && (
                <>
                  <button
                    type="button"
                    onClick={handleToggleScanner}
                    className={`inline-flex items-center gap-2 rounded-xl px-5 py-3 text-base font-semibold border transition-colors ${
                      statusData.scanner_enabled
                        ? "border-amber-400/50 bg-amber-500/15 text-amber-200 hover:bg-amber-500/25"
                        : "border-emerald-400/50 bg-emerald-500/20 text-emerald-200 hover:bg-emerald-500/30"
                    }`}
                  >
                    {statusData.scanner_enabled ? (
                      <>
                        <PauseCircle className="h-5 w-5" aria-hidden="true" />
                        <span>{t("connect.pauseScannerBtn")}</span>
                      </>
                    ) : (
                      <>
                        <PlayCircle className="h-5 w-5" aria-hidden="true" />
                        <span>{t("connect.activateScannerBtn")}</span>
                      </>
                    )}
                  </button>

                  <button
                    type="button"
                    onClick={handleSyncNow}
                    disabled={syncing || !statusData.scanner_enabled}
                    className="inline-flex items-center gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-4 py-3 text-sm font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
                  >
                    <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} aria-hidden="true" />
                    <span>{syncing ? t("connect.syncingBtn") : t("connect.syncNowBtn")}</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleDisconnect}
                    className="inline-flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm font-semibold text-red-200 hover:bg-red-500/20"
                  >
                    <Unlink className="h-4 w-4" aria-hidden="true" />
                    <span>{t("connect.disconnectGmailBtn")}</span>
                  </button>
                </>
              )}
            </div>
          </>
        )}
      </section>

      {/* Honest Planned Android Integration Card */}
      <section className="glass-panel rounded-2xl p-6 sm:p-8 space-y-3 border-purple-500/25">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Smartphone className="h-6 w-6 text-purple-400" aria-hidden="true" />
            <h2 className="text-lg font-semibold text-white">{t("connect.androidTitle")}</h2>
          </div>
          <span className="rounded-full border border-purple-400/40 bg-purple-500/15 px-3 py-1 text-xs font-semibold text-purple-200">
            {t("connect.plannedBadge")}
          </span>
        </div>
        <p className="text-sm text-slate-300 leading-relaxed">{t("connect.androidDesc")}</p>
      </section>
    </div>
  );
}
