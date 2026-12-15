import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Briefcase,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileCheck2,
  FileWarning,
  Mail,
  PauseCircle,
  PlayCircle,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Unlink,
  Upload,
  CheckCircle2,
} from "lucide-react";
import api from "../services/api";
import { useLanguage } from "../context/LanguageContext";
import { useNotifications } from "../context/NotificationContext";

function riskBadgeStyle(category) {
  if (category === "High Risk") return "border-red-500/60 bg-red-500/20 text-red-100";
  if (category === "Suspicious") return "border-orange-500/50 bg-orange-500/20 text-orange-100";
  if (category === "Needs Verification") return "border-amber-500/50 bg-amber-500/20 text-amber-100";
  return "border-emerald-500/50 bg-emerald-500/20 text-emerald-100";
}

function cardAccentStyle(category) {
  if (category === "High Risk") return "border-red-500/55 bg-red-950/20";
  if (category === "Suspicious" || category === "Needs Verification") return "border-orange-500/40 bg-orange-950/10";
  return "border-emerald-500/35 bg-[#080e1d]";
}

function pdfVerdictStyle(verdict) {
  if (verdict === "HIGH RISK") {
    return {
      card: "border-2 border-red-500/80 bg-red-950/40",
      badge: "border-red-400/60 bg-red-500/25 text-red-100",
      labelKey: "offers.pdfVerdictHigh",
    };
  }
  if (verdict === "NO MAJOR RED FLAGS FOUND") {
    return {
      card: "border border-emerald-500/60 bg-emerald-950/20",
      badge: "border-emerald-400/50 bg-emerald-500/20 text-emerald-100",
      labelKey: "offers.pdfVerdictSafe",
    };
  }
  return {
    card: "border border-orange-500/60 bg-orange-950/25",
    badge: "border-orange-400/60 bg-orange-500/20 text-orange-100",
    labelKey: "offers.pdfVerdictSuspicious",
  };
}

function matchesRiskFilter(category, filterKey) {
  if (filterKey === "all") return true;
  if (filterKey === "high") return category === "High Risk";
  if (filterKey === "suspicious") return category === "Suspicious" || category === "Needs Verification";
  if (filterKey === "low") return category === "No Major Red Flags Found";
  return true;
}

export default function EmailOffersPage() {
  const { t, uiLanguage } = useLanguage();
  const { refreshNotifications } = useNotifications();
  const [searchParams, setSearchParams] = useSearchParams();

  const [statusData, setStatusData] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [offers, setOffers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");

  // Preview vs Expanded All Views
  const [showAllEmails, setShowAllEmails] = useState(false);
  const [emailRiskFilter, setEmailRiskFilter] = useState("all");

  const [showAllOffers, setShowAllOffers] = useState(false);
  const [offerRiskFilter, setOfferRiskFilter] = useState("all");
  const [offerSearch, setOfferSearch] = useState("");

  // Secondary Compact PDF Verification Section
  const [showPdfVerifier, setShowPdfVerifier] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [pdfError, setPdfError] = useState("");
  const [pdfResult, setPdfResult] = useState(null);

  const loadAll = useCallback(async () => {
    try {
      const [statusRes, alertsRes, offersRes] = await Promise.all([
        api.get("/api/gmail/status"),
        api.get("/api/alerts"),
        api.get("/api/offers"),
      ]);
      setStatusData(statusRes.data);
      setAlerts(alertsRes.data || []);
      setOffers(offersRes.data || []);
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
    loadAll();
    const timer = setInterval(loadAll, 15000);
    return () => clearInterval(timer);
  }, [loadAll, searchParams, setSearchParams, t]);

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
      await loadAll();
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
      await loadAll();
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
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.detail || t("connect.errDisconnect"));
    }
  };

  const handlePdfUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setPdfError("");
    setPdfBusy(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await api.post("/api/offers/verify-pdf", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setPdfResult(res.data);
      setShowPdfVerifier(true);
    } catch (err) {
      setPdfError(err.response?.data?.detail || t("offers.pdfErrorUpload"));
    } finally {
      setPdfBusy(false);
      e.target.value = "";
    }
  };

  const filteredEmails = useMemo(
    () => alerts.filter((a) => matchesRiskFilter(a.risk_category, emailRiskFilter)),
    [alerts, emailRiskFilter]
  );

  const filteredOffers = useMemo(() => {
    return offers.filter((o) => {
      if (!matchesRiskFilter(o.risk_category, offerRiskFilter)) return false;
      if (offerSearch.trim()) {
        const q = offerSearch.trim().toLowerCase();
        const hay = `${o.company || ""} ${o.role || ""} ${o.subject || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [offers, offerRiskFilter, offerSearch]);

  const displayedEmails = showAllEmails ? filteredEmails : alerts.slice(0, 1);
  const displayedOffers = showAllOffers ? filteredOffers : offers.slice(0, 1);

  const statusColor =
    statusData?.status === "active"
      ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
      : statusData?.status === "permission_required" || statusData?.status === "setup_required"
      ? "border-orange-500/40 bg-orange-500/15 text-orange-300"
      : "border-slate-600 bg-slate-800/80 text-slate-300";

  const filterButtons = [
    { key: "all", label: t("offers.filterAllOffers") },
    { key: "high", label: t("offers.filterHighRisk") },
    { key: "suspicious", label: t("offers.filterSuspicious") },
    { key: "low", label: t("offers.filterLowRisk") },
  ];

  return (
    <div className="space-y-10">
      <header className="space-y-1.5">
        <div className="flex items-center gap-3">
          <Briefcase className="h-7 w-7 text-cyan-400" aria-hidden="true" />
          <h1 className="text-3xl font-bold text-white">{t("offers.title")}</h1>
        </div>
        <p className="text-base text-slate-400">{t("offers.subtitle")}</p>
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

      {/* ============================================================ */}
      {/* SECTION A – EMAIL PROTECTION                                 */}
      {/* ============================================================ */}
      <section aria-label={t("offers.sectionATitle")} className="space-y-6">
        <div className="border-b border-cyan-500/25 pb-2 flex items-center gap-2.5">
          <Mail className="h-5 w-5 text-cyan-400" aria-hidden="true" />
          <h2 className="text-xl font-bold tracking-wide text-cyan-200">{t("offers.sectionATitle")}</h2>
        </div>

        {/* Compact Gmail Connection & Scanner Controls Card */}
        <div className="glass-panel rounded-2xl p-5 sm:p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="h-5 w-5 text-cyan-400" aria-hidden="true" />
              <h3 className="text-lg font-semibold text-white">{t("connect.gmailCardTitle")}</h3>
            </div>
            {statusData && (
              <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${statusColor}`}>
                {t(`statuses.${statusData.status}`)}
              </span>
            )}
          </div>

          {loading ? (
            <p className="text-sm text-slate-400">{t("connect.loadingStatus")}</p>
          ) : (
            <>
              {!statusData?.oauth_configured && (
                <div className="rounded-xl border border-orange-500/40 bg-orange-500/10 p-4 space-y-1">
                  <div className="text-sm font-semibold text-orange-200">{t("connect.setupRequiredTitle")}</div>
                  <p className="text-xs text-slate-200">{t("connect.setupRequiredDesc")}</p>
                </div>
              )}

              {statusData?.last_error && (
                <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3.5 text-xs text-red-200">
                  {statusData.last_error}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-[#080e1d] p-4 text-sm">
                <div>
                  <span className="text-xs text-slate-400">{t("connect.connectedAsLabel")}</span>
                  <div className="font-semibold text-white truncate">
                    {statusData?.gmail_address || t("statuses.not_connected")}
                  </div>
                </div>
                <div>
                  <span className="text-xs text-slate-400">{t("connect.lastScanLabel")}</span>
                  <div className="font-semibold text-white">
                    {statusData?.last_successful_scan_at
                      ? new Date(statusData.last_successful_scan_at).toLocaleString()
                      : t("dashboard.neverScanned")}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                {(!statusData?.connected || statusData?.status === "permission_required") && (
                  <button
                    type="button"
                    onClick={handleConnectGmail}
                    disabled={!statusData?.oauth_configured}
                    className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2.5 text-sm font-semibold text-white hover:from-blue-500 hover:to-cyan-400 disabled:opacity-50"
                  >
                    <Mail className="h-4 w-4" aria-hidden="true" />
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
                      className={`inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold border transition-colors ${
                        statusData.scanner_enabled
                          ? "border-amber-400/50 bg-amber-500/15 text-amber-200 hover:bg-amber-500/25"
                          : "border-emerald-400/50 bg-emerald-500/20 text-emerald-200 hover:bg-emerald-500/30"
                      }`}
                    >
                      {statusData.scanner_enabled ? (
                        <>
                          <PauseCircle className="h-4 w-4" aria-hidden="true" />
                          <span>{t("connect.pauseScannerBtn")}</span>
                        </>
                      ) : (
                        <>
                          <PlayCircle className="h-4 w-4" aria-hidden="true" />
                          <span>{t("connect.activateScannerBtn")}</span>
                        </>
                      )}
                    </button>

                    <button
                      type="button"
                      onClick={handleDisconnect}
                      className="inline-flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm font-semibold text-red-200 hover:bg-red-500/20"
                    >
                      <Unlink className="h-4 w-4" aria-hidden="true" />
                      <span>{t("connect.disconnectGmailBtn")}</span>
                    </button>
                  </>
                )}
              </div>
            </>
          )}
        </div>

        {/* Scanned Emails – Latest Preview OR Expanded Full List */}
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <h3 className="text-lg font-bold text-white">{t("offers.scannedEmailsHeading")}</h3>
              {!showAllEmails && alerts.length > 0 && (
                <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-xs font-medium text-cyan-200">
                  {t("offers.latestPreviewBadge")}
                </span>
              )}
            </div>

            {alerts.length > 0 && (
              showAllEmails ? (
                <button
                  type="button"
                  onClick={() => {
                    setShowAllEmails(false);
                    setEmailRiskFilter("all");
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs sm:text-sm font-semibold text-slate-200 hover:bg-slate-800"
                >
                  <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                  <span>{t("offers.backToPreviewBtn")}</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => setShowAllEmails(true)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3.5 py-2 text-xs sm:text-sm font-semibold text-cyan-200 hover:bg-cyan-500/25"
                >
                  <span>{t("offers.viewAllEmailsBtn", { count: alerts.length })}</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </button>
              )
            )}
          </div>

          {showAllEmails && alerts.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {filterButtons.map((flt) => (
                <button
                  key={`email-flt-${flt.key}`}
                  type="button"
                  onClick={() => setEmailRiskFilter(flt.key)}
                  className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold border transition-colors ${
                    emailRiskFilter === flt.key
                      ? "border-cyan-400/60 bg-cyan-500/20 text-cyan-100"
                      : "border-slate-700 bg-[#080d1a] text-slate-300 hover:text-white"
                  }`}
                >
                  {flt.label}
                </button>
              ))}
            </div>
          )}

          {alerts.length === 0 ? (
            <div className="glass-panel rounded-2xl p-6 text-sm text-slate-300">
              {t("offers.noScannedEmails")}
            </div>
          ) : displayedEmails.length === 0 ? (
            <div className="glass-panel rounded-2xl p-6 text-sm text-slate-300">
              {t("offers.noEmailsMatch")}
            </div>
          ) : (
            <div className="space-y-4">
              {displayedEmails.map((alert) => {
                const reasons = uiLanguage === "te" ? alert.reasons_te : alert.reasons_en;
                return (
                  <article
                    key={alert.id}
                    className={`rounded-2xl border p-5 space-y-3.5 ${cardAccentStyle(alert.risk_category)}`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1 min-w-0 flex-1">
                        <h4 className="text-base sm:text-lg font-bold text-white line-clamp-2">
                          {alert.subject || "(No Subject)"}
                        </h4>
                        <p className="text-xs text-slate-400 truncate">
                          {alert.sender_name || alert.claimed_company || ""}
                          {alert.sender_email ? ` <${alert.sender_email}>` : ""}
                          {" • "}
                          {new Date(alert.detected_at).toLocaleString()}
                        </p>
                      </div>

                      <span
                        className={`rounded-full border px-3 py-1 text-xs font-bold shrink-0 ${riskBadgeStyle(
                          alert.risk_category
                        )}`}
                      >
                        {t(`statuses.${alert.risk_category}`)} ({alert.risk_score}/100)
                      </span>
                    </div>

                    {reasons?.length > 0 && (
                      <ul className="list-disc list-inside space-y-1 text-sm text-slate-200">
                        {reasons.slice(0, 2).map((r, idx) => (
                          <li key={idx}>{r}</li>
                        ))}
                      </ul>
                    )}

                    <div className="flex flex-wrap items-center gap-2.5 pt-1">
                      <Link
                        to={`/alerts/${alert.id}`}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25"
                      >
                        <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{t("offers.viewCompleteAnalysis")}</span>
                      </Link>

                      {alert.gmail_web_url && (
                        <a
                          href={alert.gmail_web_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900/80 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
                        >
                          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{t("offers.openOriginalGmail")}</span>
                        </a>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* ============================================================ */}
      {/* SECTION B – INTERNSHIP OFFERS                                */}
      {/* ============================================================ */}
      <section aria-label={t("offers.sectionBTitle")} className="space-y-6 pt-4 border-t border-cyan-500/20">
        <div className="border-b border-cyan-500/25 pb-2 flex items-center gap-2.5">
          <Briefcase className="h-5 w-5 text-cyan-400" aria-hidden="true" />
          <h2 className="text-xl font-bold tracking-wide text-cyan-200">{t("offers.sectionBTitle")}</h2>
        </div>

        {/* Internship Offers – Latest Preview OR Expanded All Offers */}
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <h3 className="text-lg font-bold text-white">{t("offers.internshipOffersHeading")}</h3>
              {!showAllOffers && offers.length > 0 && (
                <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-xs font-medium text-cyan-200">
                  {t("offers.latestPreviewBadge")}
                </span>
              )}
            </div>

            {offers.length > 0 && (
              showAllOffers ? (
                <button
                  type="button"
                  onClick={() => {
                    setShowAllOffers(false);
                    setOfferRiskFilter("all");
                    setOfferSearch("");
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs sm:text-sm font-semibold text-slate-200 hover:bg-slate-800"
                >
                  <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                  <span>{t("offers.backToPreviewBtn")}</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => setShowAllOffers(true)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3.5 py-2 text-xs sm:text-sm font-semibold text-cyan-200 hover:bg-cyan-500/25"
                >
                  <span>{t("offers.viewAllOffersBtn", { count: offers.length })}</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </button>
              )
            )}
          </div>

          {showAllOffers && offers.length > 0 && (
            <div className="glass-panel rounded-2xl p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
              <div className="flex flex-wrap gap-2">
                {filterButtons.map((flt) => (
                  <button
                    key={`offer-flt-${flt.key}`}
                    type="button"
                    onClick={() => setOfferRiskFilter(flt.key)}
                    className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold border transition-colors ${
                      offerRiskFilter === flt.key
                        ? "border-cyan-400/60 bg-cyan-500/20 text-cyan-100"
                        : "border-slate-700 bg-[#080d1a] text-slate-300 hover:text-white"
                    }`}
                  >
                    {flt.label}
                  </button>
                ))}
              </div>

              <div className="relative w-full md:w-64">
                <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" aria-hidden="true" />
                <input
                  type="text"
                  value={offerSearch}
                  onChange={(e) => setOfferSearch(e.target.value)}
                  placeholder={t("offers.searchPlaceholder")}
                  className="w-full rounded-xl border border-slate-700 bg-[#080d1a] pl-9 pr-3 py-2 text-xs sm:text-sm text-white focus:border-cyan-400 focus:outline-none"
                />
              </div>
            </div>
          )}

          {offers.length === 0 ? (
            <div className="glass-panel rounded-2xl p-6 text-sm text-slate-300">
              {t("offers.noScannedEmails")}
            </div>
          ) : displayedOffers.length === 0 ? (
            <div className="glass-panel rounded-2xl p-6 text-sm text-slate-300">
              {t("offers.noOffersMatch")}
            </div>
          ) : (
            <div className="space-y-4">
              {displayedOffers.map((opp) => {
                const reasons = uiLanguage === "te" ? opp.reasons_te : opp.reasons_en;
                return (
                  <article
                    key={opp.alert_id}
                    className={`rounded-2xl border p-5 space-y-3.5 ${cardAccentStyle(opp.risk_category)}`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1 min-w-0 flex-1">
                        <h4 className="text-base sm:text-lg font-bold text-white line-clamp-2">
                          {opp.role}
                        </h4>
                        <p className="text-xs text-slate-300 truncate">
                          {opp.company}
                          {opp.stipend ? ` • ${opp.stipend}` : ""}
                          {opp.location ? ` • ${opp.location}` : ""}
                        </p>
                      </div>

                      <span
                        className={`rounded-full border px-3 py-1 text-xs font-bold shrink-0 ${riskBadgeStyle(
                          opp.risk_category
                        )}`}
                      >
                        {t(`statuses.${opp.risk_category}`)}
                      </span>
                    </div>

                    {reasons?.length > 0 && (
                      <ul className="list-disc list-inside space-y-1 text-sm text-slate-200">
                        {reasons.slice(0, 2).map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    )}

                    <div className="flex flex-wrap items-center gap-2.5 pt-1">
                      <Link
                        to={`/alerts/${opp.alert_id}`}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25"
                      >
                        <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{t("offers.viewCompleteAnalysis")}</span>
                      </Link>

                      <a
                        href={opp.gmail_web_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900/80 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
                      >
                        <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{t("offers.openOriginalGmail")}</span>
                      </a>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>

        {/* Secondary Compact Expandable Fake Offer Letter Verification (PDF) */}
        <div className="glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <FileCheck2 className="h-5 w-5 text-cyan-400 shrink-0" aria-hidden="true" />
              <h3 className="text-base font-semibold text-white">{t("offers.pdfVerifyTitle")}</h3>
            </div>

            <button
              type="button"
              onClick={() => setShowPdfVerifier(!showPdfVerifier)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-400/35 bg-cyan-500/10 px-3.5 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/20"
            >
              <span>{showPdfVerifier ? t("offers.hidePdfVerifyBtn") : t("offers.verifyPdfToggleBtn")}</span>
              {showPdfVerifier ? (
                <ChevronUp className="h-4 w-4" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>

          {showPdfVerifier && (
            <div className="space-y-4 pt-2 border-t border-slate-800">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <p className="text-xs sm:text-sm text-slate-300 max-w-xl">{t("offers.pdfVerifyDesc")}</p>
                <label className="cursor-pointer inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2.5 text-xs sm:text-sm font-semibold text-white hover:from-blue-500 hover:to-cyan-400 shrink-0">
                  <Upload className="h-4 w-4" aria-hidden="true" />
                  <span>{pdfBusy ? t("offers.pdfAnalyzingBtn") : t("offers.pdfChooseBtn")}</span>
                  <input
                    type="file"
                    accept=".pdf,application/pdf"
                    className="sr-only"
                    disabled={pdfBusy}
                    onChange={handlePdfUpload}
                  />
                </label>
              </div>

              {pdfError && (
                <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-3.5 text-sm text-red-200">
                  {pdfError}
                </div>
              )}

              {pdfResult && (() => {
                const vStyle = pdfVerdictStyle(pdfResult.verdict_category);
                const pdfReasons = uiLanguage === "te" ? pdfResult.reasons_te : pdfResult.reasons_en;
                const pdfRec =
                  uiLanguage === "te" ? pdfResult.recommended_action_te : pdfResult.recommended_action_en;
                const pdfDisc = uiLanguage === "te" ? pdfResult.disclaimer_te : pdfResult.disclaimer_en;

                return (
                  <div className={`rounded-xl p-4 sm:p-5 space-y-4 ${vStyle.card}`}>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-2 text-xs text-slate-300">
                          <FileWarning className="h-4 w-4 text-cyan-300" aria-hidden="true" />
                          <span>{pdfResult.filename}</span>
                        </div>
                        <div className="text-base font-bold text-white">
                          {pdfResult.company} — {pdfResult.role}
                        </div>
                        <div className="text-xs text-slate-300">
                          {pdfResult.stipend ? `${t("offers.stipendLabel")}: ${pdfResult.stipend}` : ""}
                          {pdfResult.recruiter_email ? ` • ${pdfResult.recruiter_email}` : ""}
                        </div>
                      </div>

                      <span className={`rounded-full border px-3 py-1 text-xs font-bold ${vStyle.badge}`}>
                        {t(vStyle.labelKey)} ({pdfResult.risk_score}/100)
                      </span>
                    </div>

                    <ul className="list-disc list-inside space-y-1 text-xs sm:text-sm text-slate-100">
                      {pdfReasons.map((r, i) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ul>

                    <div className="rounded-lg border border-blue-500/30 bg-blue-950/25 p-3 space-y-1 text-xs">
                      <p className="text-slate-100 font-medium">{pdfRec}</p>
                      <p className="text-slate-400">{pdfDisc}</p>
                    </div>
                  </div>
                );
              })()}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
