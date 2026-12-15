import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  ExternalLink,
  RefreshCw,
  Send,
  ShieldCheck,
  Trash2,
  UserPlus,
  XCircle,
} from "lucide-react";
import api from "../services/api";
import { useLanguage } from "../context/LanguageContext";
import VoiceExplanationControls from "../components/VoiceExplanationControls";

function riskBadgeStyle(category) {
  if (category === "High Risk") return "border-red-500/50 bg-red-500/15 text-red-200";
  if (category === "Suspicious") return "border-orange-500/50 bg-orange-500/15 text-orange-200";
  if (category === "Needs Verification") return "border-amber-500/50 bg-amber-500/15 text-amber-200";
  return "border-emerald-500/40 bg-emerald-500/15 text-emerald-200";
}

export default function AlertsSafetyPage() {
  const { t, uiLanguage } = useLanguage();
  const [alerts, setAlerts] = useState([]);
  const [alertLangMap, setAlertLangMap] = useState({});
  const [guardians, setGuardians] = useState([]);
  const [loading, setLoading] = useState(true);

  const [guardianForm, setGuardianForm] = useState({
    guardian_name: "",
    guardian_email: "",
    relationship: "Parent",
    student_consent: false,
  });
  const [guardianLoading, setGuardianLoading] = useState(false);
  const [resendingId, setResendingId] = useState(null);
  const [guardianMsg, setGuardianMsg] = useState("");
  const [guardianErr, setGuardianErr] = useState("");
  const [loadErr, setLoadErr] = useState("");

  const [reportForm, setReportForm] = useState({
    reported_company: "",
    reported_domain: "",
    scam_type: "Registration Fee Fraud",
    description: "",
  });
  const [reportMsg, setReportMsg] = useState("");
  const [reportErr, setReportErr] = useState("");

  const loadData = useCallback(async () => {
    try {
      const [alertsRes, guardiansRes] = await Promise.all([
        api.get("/api/alerts"),
        api.get("/api/guardian"),
      ]);
      setAlerts(alertsRes.data);
      setGuardians(guardiansRes.data);
      setLoadErr("");
    } catch (err) {
      setLoadErr(err.response?.data?.detail || t("alerts.errLoadAlerts"));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 15000);
    return () => clearInterval(timer);
  }, [loadData]);

  const getAlertLang = (alertId) => alertLangMap[alertId] || uiLanguage;

  const handleDismissAlert = async (alertId) => {
    await api.post(`/api/alerts/${alertId}/dismiss`);
    setAlerts((prev) => prev.map((a) => (a.id === alertId ? { ...a, is_dismissed: true } : a)));
  };

  const handleInviteGuardian = async (e) => {
    e.preventDefault();
    setGuardianMsg("");
    setGuardianErr("");
    if (!guardianForm.student_consent) {
      setGuardianErr(t("alerts.errConsentRequired"));
      return;
    }
    setGuardianLoading(true);
    try {
      await api.post("/api/guardian/invite", guardianForm);
      setGuardianMsg(t("alerts.msgGuardianInvited"));
      setGuardianForm({
        guardian_name: "",
        guardian_email: "",
        relationship: "Parent",
        student_consent: false,
      });
      await loadData();
    } catch (err) {
      // Honest delivery error — never show a fake invitation-sent message
      setGuardianErr(err.response?.data?.detail || t("alerts.errGuardianInvite"));
    } finally {
      setGuardianLoading(false);
    }
  };

  const handleResendGuardian = async (id) => {
    setGuardianMsg("");
    setGuardianErr("");
    setResendingId(id);
    try {
      await api.post(`/api/guardian/${id}/resend`);
      setGuardianMsg(t("alerts.msgGuardianResent"));
      await loadData();
    } catch (err) {
      setGuardianErr(err.response?.data?.detail || t("alerts.errGuardianResend"));
    } finally {
      setResendingId(null);
    }
  };

  const handleDisconnectGuardian = async (id) => {
    setGuardianMsg("");
    setGuardianErr("");
    try {
      await api.post(`/api/guardian/${id}/disconnect`);
      await loadData();
    } catch (err) {
      setGuardianErr(err.response?.data?.detail || t("alerts.errGuardianDisconnect"));
    }
  };

  const handleSubmitReport = async (e) => {
    e.preventDefault();
    setReportMsg("");
    setReportErr("");
    if (reportForm.description.trim().length < 10) {
      setReportErr(t("alerts.errReportDescShort"));
      return;
    }
    try {
      await api.post("/api/reports", reportForm);
      setReportMsg(t("alerts.reportSubmitted"));
      setReportForm({
        reported_company: "",
        reported_domain: "",
        scam_type: "Registration Fee Fraud",
        description: "",
      });
    } catch (err) {
      setReportErr(err.response?.data?.detail || t("alerts.errReportSubmit"));
    }
  };

  const visibleAlerts = alerts.filter((a) => !a.is_dismissed);

  return (
    <div className="space-y-10">
      <header className="space-y-2">
        <div className="flex items-center gap-3">
          <AlertTriangle className="h-7 w-7 text-cyan-400" aria-hidden="true" />
          <h1 className="text-3xl font-bold text-white">{t("alerts.title")}</h1>
        </div>
        <p className="text-base text-slate-400">{t("alerts.subtitle")}</p>
      </header>

      {/* SECTION 1: Important Risk Alerts */}
      <section className="space-y-4">
        <h2 className="text-xl font-bold text-white border-b border-cyan-500/20 pb-2">
          {t("alerts.section1Title")}
        </h2>

        {loadErr && (
          <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
            {loadErr}
          </div>
        )}

        {loading ? (
          <div className="glass-panel rounded-2xl p-6 text-slate-400">{t("alerts.loadingAlerts")}</div>
        ) : visibleAlerts.length === 0 ? (
          <div className="glass-panel rounded-2xl p-6 text-slate-300 text-sm">{t("alerts.noAlerts")}</div>
        ) : (
          <div className="space-y-5">
            {visibleAlerts.map((alert) => {
              const lang = getAlertLang(alert.id);
              const reasons = lang === "te" ? alert.reasons_te : alert.reasons_en;
              const recAction = lang === "te" ? alert.recommended_action_te : alert.recommended_action_en;
              const fullExplanation = lang === "te" ? alert.explanation_te : alert.explanation_en;
              const verDetails =
                lang === "te"
                  ? alert.company_verification_details_te
                  : alert.company_verification_details_en;

              return (
                <article key={alert.id} className="glass-panel rounded-2xl p-6 space-y-5">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2.5">
                        <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${riskBadgeStyle(alert.risk_category)}`}>
                          {t(`statuses.${alert.risk_category}`)} — {alert.risk_score}/100
                        </span>
                        <span className="text-xs text-slate-400">
                          {t("alerts.detectedAtLabel")}: {new Date(alert.detected_at).toLocaleString()}
                        </span>
                      </div>
                      <h3 className="text-lg font-semibold text-white">{alert.subject}</h3>
                      <p className="text-sm text-slate-400">
                        {alert.sender_name ? `${alert.sender_name} ` : ""}
                        {alert.sender_email ? `<${alert.sender_email}>` : ""}
                        {alert.claimed_company ? ` • ${alert.claimed_company}` : ""}
                      </p>
                    </div>

                    {/* English / Telugu Explanation Toggle right next to AI result */}
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-slate-400">{t("alerts.explanationLangLabel")}:</span>
                      <div className="inline-flex rounded-lg border border-slate-700 bg-[#080d1a] p-0.5">
                        <button
                          type="button"
                          onClick={() => setAlertLangMap({ ...alertLangMap, [alert.id]: "en" })}
                          className={`px-2.5 py-1 text-xs font-medium rounded-md ${
                            lang === "en" ? "bg-cyan-600 text-white" : "text-slate-300"
                          }`}
                        >
                          English
                        </button>
                        <button
                          type="button"
                          onClick={() => setAlertLangMap({ ...alertLangMap, [alert.id]: "te" })}
                          className={`px-2.5 py-1 text-xs font-medium rounded-md ${
                            lang === "te" ? "bg-cyan-600 text-white" : "text-slate-300"
                          }`}
                        >
                          తెలుగు
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Exact Reasons */}
                  <div className="space-y-1.5">
                    <h4 className="text-sm font-semibold text-cyan-200">{t("alerts.reasonsLabel")}</h4>
                    <ul className="list-disc list-inside space-y-1 text-sm text-slate-200">
                      {reasons.map((r, i) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ul>
                  </div>

                  {/* Automatic Company Verification Summary */}
                  <div className="rounded-xl border border-slate-700/80 bg-[#080e1d] p-4 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 text-sm font-semibold text-slate-200">
                        <Building2 className="h-4 w-4 text-cyan-400" aria-hidden="true" />
                        <span>{t("alerts.companyCheckLabel")}</span>
                      </div>
                      <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-xs font-medium text-cyan-200">
                        {t(`statuses.${alert.company_verification_status}`)}
                      </span>
                    </div>
                    <ul className="list-disc list-inside space-y-1 text-xs text-slate-300">
                      {verDetails.map((d, idx) => (
                        <li key={idx}>{d}</li>
                      ))}
                    </ul>
                  </div>

                  {/* Recommended Next Action */}
                  <div className="rounded-xl border border-blue-500/30 bg-blue-950/25 p-4">
                    <h4 className="text-sm font-semibold text-blue-200 mb-1">
                      {t("alerts.recommendedActionLabel")}
                    </h4>
                    <p className="text-sm text-slate-200">{recAction}</p>
                  </div>

                  {/* Voice Controls + Full Analysis + Dismiss */}
                  <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
                    <VoiceExplanationControls text={fullExplanation} lang={lang} />

                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to={`/alerts/${alert.id}`}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3.5 py-2 text-xs font-medium text-cyan-200 hover:bg-cyan-500/20"
                      >
                        <span>{t("notifications.viewAnalysis")}</span>
                        <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                      <button
                        type="button"
                        onClick={() => handleDismissAlert(alert.id)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-600 bg-slate-800/70 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-700"
                      >
                        <XCircle className="h-4 w-4" aria-hidden="true" />
                        <span>{t("alerts.dismissBtn")}</span>
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      {/* SECTION 2: Simple Explanation & What To Do */}
      <section className="space-y-5">
        <h2 className="text-xl font-bold text-white border-b border-cyan-500/20 pb-2">
          {t("alerts.section2Title")}
        </h2>

        <div className="glass-panel rounded-2xl p-6 space-y-4">
          <ul className="space-y-3 text-sm text-slate-200">
            {[
              t("alerts.safetyRule1"),
              t("alerts.safetyRule2"),
              t("alerts.safetyRule3"),
              t("alerts.safetyRule4"),
            ].map((rule, idx) => (
              <li key={idx} className="flex items-start gap-3">
                <ShieldCheck className="h-5 w-5 text-emerald-400 shrink-0 mt-0.5" aria-hidden="true" />
                <span>{rule}</span>
              </li>
            ))}
          </ul>

          <div className="pt-4 border-t border-slate-800">
            <h3 className="text-base font-semibold text-white mb-3">{t("alerts.reportTitle")}</h3>
            {reportMsg && (
              <div role="status" className="mb-3 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">
                {reportMsg}
              </div>
            )}
            {reportErr && (
              <div role="alert" className="mb-3 rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-200">
                {reportErr}
              </div>
            )}
            <form onSubmit={handleSubmitReport} className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label htmlFor="rep-company" className="block text-xs font-medium text-slate-300 mb-1">
                  {t("alerts.reportCompany")}
                </label>
                <input
                  id="rep-company"
                  type="text"
                  value={reportForm.reported_company}
                  onChange={(e) => setReportForm({ ...reportForm, reported_company: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-3.5 py-2.5 text-sm text-white focus:border-cyan-400 focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="rep-domain" className="block text-xs font-medium text-slate-300 mb-1">
                  {t("alerts.reportDomain")}
                </label>
                <input
                  id="rep-domain"
                  type="text"
                  value={reportForm.reported_domain}
                  onChange={(e) => setReportForm({ ...reportForm, reported_domain: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-3.5 py-2.5 text-sm text-white focus:border-cyan-400 focus:outline-none"
                />
              </div>
              <div className="md:col-span-2">
                <label htmlFor="rep-desc" className="block text-xs font-medium text-slate-300 mb-1">
                  {t("alerts.reportDesc")}
                </label>
                <textarea
                  id="rep-desc"
                  rows={2}
                  required
                  value={reportForm.description}
                  onChange={(e) => setReportForm({ ...reportForm, description: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-3.5 py-2.5 text-sm text-white focus:border-cyan-400 focus:outline-none"
                />
              </div>
              <div>
                <button
                  type="submit"
                  className="inline-flex items-center gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-4 py-2.5 text-sm font-semibold text-cyan-200 hover:bg-cyan-500/25"
                >
                  <Send className="h-4 w-4" aria-hidden="true" />
                  <span>{t("alerts.submitReportBtn")}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      </section>

      {/* SECTION 3: Guardian Protection */}
      <section className="space-y-5">
        <h2 className="text-xl font-bold text-white border-b border-cyan-500/20 pb-2">
          {t("alerts.section3Title")}
        </h2>

        <div className="glass-panel rounded-2xl p-6 space-y-6">
          <p className="text-sm text-slate-300 leading-relaxed">{t("alerts.guardianDesc")}</p>

          {guardianMsg && (
            <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-4 text-sm text-emerald-200 flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{guardianMsg}</span>
            </div>
          )}

          {guardianErr && (
            <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
              {guardianErr}
            </div>
          )}

          <form onSubmit={handleInviteGuardian} className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label htmlFor="g-name" className="block text-sm font-medium text-slate-200 mb-1.5">
                {t("alerts.guardianName")}
              </label>
              <input
                id="g-name"
                type="text"
                required
                value={guardianForm.guardian_name}
                onChange={(e) => setGuardianForm({ ...guardianForm, guardian_name: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-2.5 text-white focus:border-cyan-400 focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="g-email" className="block text-sm font-medium text-slate-200 mb-1.5">
                {t("alerts.guardianEmail")}
              </label>
              <input
                id="g-email"
                type="email"
                required
                value={guardianForm.guardian_email}
                onChange={(e) => setGuardianForm({ ...guardianForm, guardian_email: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-2.5 text-white focus:border-cyan-400 focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="g-rel" className="block text-sm font-medium text-slate-200 mb-1.5">
                {t("alerts.relationship")}
              </label>
              <input
                id="g-rel"
                type="text"
                required
                value={guardianForm.relationship}
                onChange={(e) => setGuardianForm({ ...guardianForm, relationship: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-2.5 text-white focus:border-cyan-400 focus:outline-none"
              />
            </div>

            <div className="md:col-span-3">
              <label className="flex items-start gap-3 text-sm text-slate-200 cursor-pointer">
                <input
                  type="checkbox"
                  checked={guardianForm.student_consent}
                  onChange={(e) => setGuardianForm({ ...guardianForm, student_consent: e.target.checked })}
                  className="mt-1 h-4 w-4 rounded border-slate-600 bg-[#080d1a] text-cyan-500"
                />
                <span>{t("alerts.consentLabel")}</span>
              </label>
            </div>

            <div className="md:col-span-3">
              <button
                type="submit"
                disabled={guardianLoading}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-purple-600 to-blue-600 px-5 py-3 text-sm font-semibold text-white hover:from-purple-500 hover:to-blue-500 disabled:opacity-50"
              >
                <UserPlus className="h-4 w-4" aria-hidden="true" />
                <span>{guardianLoading ? t("alerts.sendingInviteBtn") : t("alerts.sendInviteBtn")}</span>
              </button>
            </div>
          </form>

          {/* Existing Guardians */}
          <div className="space-y-3 pt-4 border-t border-slate-800">
            {guardians.length === 0 ? (
              <p className="text-sm text-slate-400">{t("alerts.noGuardians")}</p>
            ) : (
              guardians.map((g) => (
                <div
                  key={g.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#080e1d] p-4"
                >
                  <div>
                    <div className="flex items-center gap-2.5">
                      <span className="font-semibold text-white">{g.guardian_name}</span>
                      <span className="text-xs text-slate-400">({g.relationship})</span>
                      <span className="rounded-full border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-0.5 text-xs font-medium text-cyan-200">
                        {t(`statuses.${g.status}`)}
                      </span>
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">{g.guardian_email}</div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {(g.status === "Pending" || g.status === "Expired") && (
                      <button
                        type="button"
                        onClick={() => handleResendGuardian(g.id)}
                        disabled={resendingId === g.id}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-2 text-xs font-medium text-cyan-200 hover:bg-cyan-500/20 disabled:opacity-50"
                      >
                        <RefreshCw className={`h-3.5 w-3.5 ${resendingId === g.id ? "animate-spin" : ""}`} aria-hidden="true" />
                        <span>{resendingId === g.id ? t("alerts.resendingBtn") : t("alerts.resendGuardianBtn")}</span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleDisconnectGuardian(g.id)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs font-medium text-red-200 hover:bg-red-500/20"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{t("alerts.disconnectGuardianBtn")}</span>
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
