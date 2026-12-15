import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertOctagon, ArrowRight, CheckCircle2, RefreshCw, ShieldAlert, ShieldCheck, Trash2, UserCheck, UserPlus } from "lucide-react";
import api from "../services/api";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";

const DONUT_RADIUS = 74;
const DONUT_CIRCUMFERENCE = 2 * Math.PI * DONUT_RADIUS;

export default function DashboardPage() {
  const { user } = useAuth();
  const { t, uiLanguage } = useLanguage();

  const [summary, setSummary] = useState(null);
  const [guardians, setGuardians] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [mounted, setMounted] = useState(false);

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

  const fetchDashboard = useCallback(async () => {
    try {
      const [dashRes, guardRes] = await Promise.all([
        api.get("/api/dashboard"),
        api.get("/api/guardian"),
      ]);
      setSummary(dashRes.data);
      setGuardians(guardRes.data || []);
      setError("");
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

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
      await fetchDashboard();
    } catch (err) {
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
      await fetchDashboard();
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
      await fetchDashboard();
    } catch (err) {
      setGuardianErr(err.response?.data?.detail || t("alerts.errGuardianDisconnect"));
    }
  };

  useEffect(() => {
    fetchDashboard();
    const timer = setInterval(fetchDashboard, 15000);
    return () => clearInterval(timer);
  }, [fetchDashboard]);

  useEffect(() => {
    if (!loading) {
      const id = requestAnimationFrame(() => setMounted(true));
      return () => cancelAnimationFrame(id);
    }
  }, [loading]);

  const displayName = summary?.student_full_name || user?.full_name || "";
  const greeting = displayName
    ? t("dashboard.welcomeBack", { name: displayName })
    : t("dashboard.welcomeGeneric");

  const highRiskAlert = summary?.active_high_risk_alert;
  const highRiskReasons = highRiskAlert
    ? uiLanguage === "te"
      ? highRiskAlert.reasons_te
      : highRiskAlert.reasons_en
    : [];

  const highCount = summary?.high_risk_count ?? 0;
  const suspCount = summary?.suspicious_count ?? 0;
  const lowCount = summary?.low_risk_count ?? 0;
  const segmentTotal = highCount + suspCount + lowCount;
  const centerTotal = summary?.total_recruitment_emails ?? segmentTotal;

  const highLen = segmentTotal > 0 ? (highCount / segmentTotal) * DONUT_CIRCUMFERENCE : 0;
  const suspLen = segmentTotal > 0 ? (suspCount / segmentTotal) * DONUT_CIRCUMFERENCE : 0;
  const lowLen = segmentTotal > 0 ? (lowCount / segmentTotal) * DONUT_CIRCUMFERENCE : 0;

  return (
    <div className="space-y-8">
      {/* A. Welcome Message */}
      <header className="space-y-1.5">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">{greeting}</h1>
        <p className="text-base text-slate-400">{t("dashboard.subtitle")}</p>
      </header>

      {error && (
        <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
          {error}
        </div>
      )}

      {loading ? (
        <div className="glass-panel rounded-2xl p-8 text-slate-400">Loading dashboard...</div>
      ) : (
        <div className="space-y-8">
          {/* B. High-Risk Internship Alert (OR reassuring safety message when none exists) */}
          {highRiskAlert ? (
            <section
              aria-label={t("dashboard.activeHighRiskTitle")}
              className="rounded-2xl border-2 border-red-500/80 bg-gradient-to-br from-red-950/65 via-[#1a0910] to-[#0b0e19] p-6 sm:p-7 shadow-glow-danger space-y-5"
            >
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="flex items-start gap-4 min-w-0">
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-red-500/25 border border-red-400/60">
                    <AlertOctagon className="h-7 w-7 text-red-300" aria-hidden="true" />
                  </div>
                  <div className="space-y-1 min-w-0">
                    <span className="inline-block text-xs font-bold uppercase tracking-wider text-red-300">
                      {t("dashboard.activeHighRiskTitle")}
                    </span>
                    <h2 className="text-xl sm:text-2xl font-bold text-white break-words">
                      {highRiskAlert.claimed_company || highRiskAlert.sender_name || t("admin.unknownCompany")}
                    </h2>
                    <p className="text-sm text-slate-200 break-words line-clamp-2">
                      {highRiskAlert.subject || "(No Subject)"}
                    </p>
                  </div>
                </div>

                <span className="rounded-full border border-red-400/60 bg-red-500/25 px-4 py-1.5 text-sm font-bold text-red-100 shrink-0">
                  {t("statuses.High Risk")} ({highRiskAlert.risk_score}/100)
                </span>
              </div>

              {highRiskReasons?.length > 0 && (
                <ul className="rounded-xl border border-red-500/35 bg-black/30 p-4 list-disc list-inside space-y-1 text-sm text-red-100">
                  {highRiskReasons.slice(0, 2).map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              )}

              <div className="flex justify-end">
                <Link
                  to={`/alerts/${highRiskAlert.id}`}
                  className="inline-flex items-center gap-2 rounded-xl bg-red-600 px-5 py-3 text-sm font-bold text-white hover:bg-red-500 transition-colors"
                >
                  <span>{t("dashboard.viewCompleteAnalysis")}</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </div>
            </section>
          ) : (
            <section
              aria-label={t("dashboard.safeStatusTitle")}
              className="rounded-2xl border border-emerald-500/40 bg-emerald-950/20 p-6 flex items-start gap-4"
            >
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-500/15 border border-emerald-400/40">
                <ShieldCheck className="h-6 w-6 text-emerald-300" aria-hidden="true" />
              </div>
              <div className="space-y-1">
                <h2 className="text-lg font-bold text-emerald-200">{t("dashboard.safeStatusTitle")}</h2>
                <p className="text-sm text-slate-300">{t("dashboard.safeStatusDesc")}</p>
              </div>
            </section>
          )}

          {/* C. Internship Safety Overview – Circular Donut / Ring Chart */}
          <section
            aria-label={t("dashboard.safetyOverviewTitle")}
            className="glass-panel rounded-2xl p-6 sm:p-8 space-y-6"
          >
            <div className="flex items-center gap-2.5">
              <ShieldAlert className="h-6 w-6 text-cyan-400" aria-hidden="true" />
              <h2 className="text-xl font-bold text-white">{t("dashboard.safetyOverviewTitle")}</h2>
            </div>

            <div className="flex flex-col md:flex-row items-center justify-center md:justify-between gap-8 py-2">
              {/* Donut / Ring SVG */}
              <div className="relative h-56 w-56 shrink-0 flex items-center justify-center">
                <svg viewBox="0 0 200 200" className="h-full w-full -rotate-90" role="img" aria-label={t("dashboard.safetyOverviewTitle")}>
                  {/* Base track */}
                  <circle
                    cx="100"
                    cy="100"
                    r={DONUT_RADIUS}
                    fill="none"
                    stroke="#1e293b"
                    strokeWidth="22"
                  />

                  {segmentTotal > 0 && (
                    <>
                      {/* Green: No Major Red Flags */}
                      {lowCount > 0 && (
                        <circle
                          cx="100"
                          cy="100"
                          r={DONUT_RADIUS}
                          fill="none"
                          stroke="#10b981"
                          strokeWidth="22"
                          strokeLinecap="butt"
                          strokeDasharray={`${mounted ? lowLen : 0} ${DONUT_CIRCUMFERENCE}`}
                          strokeDashoffset={-(highLen + suspLen)}
                          className="transition-all duration-700 ease-out"
                        />
                      )}

                      {/* Orange: Suspicious / Needs Verification */}
                      {suspCount > 0 && (
                        <circle
                          cx="100"
                          cy="100"
                          r={DONUT_RADIUS}
                          fill="none"
                          stroke="#f97316"
                          strokeWidth="22"
                          strokeLinecap="butt"
                          strokeDasharray={`${mounted ? suspLen : 0} ${DONUT_CIRCUMFERENCE}`}
                          strokeDashoffset={-highLen}
                          className="transition-all duration-700 ease-out"
                        />
                      )}

                      {/* Red: High Risk */}
                      {highCount > 0 && (
                        <circle
                          cx="100"
                          cy="100"
                          r={DONUT_RADIUS}
                          fill="none"
                          stroke="#ef4444"
                          strokeWidth="22"
                          strokeLinecap="butt"
                          strokeDasharray={`${mounted ? highLen : 0} ${DONUT_CIRCUMFERENCE}`}
                          strokeDashoffset="0"
                          className="transition-all duration-700 ease-out"
                        />
                      )}
                    </>
                  )}
                </svg>

                {/* Center Count */}
                <div className="absolute inset-0 flex flex-col items-center justify-center text-center pointer-events-none px-4">
                  <span className="text-4xl font-extrabold text-white tracking-tight">{centerTotal}</span>
                  <span className="text-xs font-medium text-slate-400 mt-1">
                    {t("dashboard.totalAnalyzedLabel")}
                  </span>
                </div>
              </div>

              {/* Clean Legend with Actual Backend Counts */}
              <div className="flex-1 w-full max-w-md space-y-3">
                <div className="flex items-center justify-between rounded-xl border border-red-500/30 bg-red-950/20 px-4 py-3.5">
                  <div className="flex items-center gap-3">
                    <span className="h-3.5 w-3.5 rounded-full bg-red-500 shrink-0" />
                    <span className="text-sm font-medium text-red-100">{t("dashboard.highRiskLegend")}</span>
                  </div>
                  <span className="text-lg font-bold text-red-200">{highCount}</span>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-orange-500/30 bg-orange-950/20 px-4 py-3.5">
                  <div className="flex items-center gap-3">
                    <span className="h-3.5 w-3.5 rounded-full bg-orange-500 shrink-0" />
                    <span className="text-sm font-medium text-orange-100">{t("dashboard.suspiciousLegend")}</span>
                  </div>
                  <span className="text-lg font-bold text-orange-200">{suspCount}</span>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-emerald-500/30 bg-emerald-950/20 px-4 py-3.5">
                  <div className="flex items-center gap-3">
                    <span className="h-3.5 w-3.5 rounded-full bg-emerald-500 shrink-0" />
                    <span className="text-sm font-medium text-emerald-100">{t("dashboard.lowRiskLegend")}</span>
                  </div>
                  <span className="text-lg font-bold text-emerald-200">{lowCount}</span>
                </div>

                {centerTotal === 0 && (
                  <p className="text-xs text-slate-400 pt-1 leading-relaxed">
                    {t("dashboard.donutEmptyHint")}
                  </p>
                )}
              </div>
            </div>
          </section>

          {/* Direct Guardian Protection Panel (Add / Resend / Disconnect directly on Dashboard) */}
          <section className="glass-panel rounded-2xl p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <UserCheck className="h-5 w-5 text-purple-300 shrink-0" aria-hidden="true" />
                <div className="flex items-center gap-2.5 flex-wrap">
                  <h2 className="text-lg font-semibold text-white">{t("dashboard.guardianShortcutTitle")}</h2>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                      summary?.guardian_status === "Accepted"
                        ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                        : summary?.guardian_status === "Pending"
                        ? "border-amber-500/40 bg-amber-500/15 text-amber-200"
                        : "border-slate-600 bg-slate-800/70 text-slate-300"
                    }`}
                  >
                    {t(`statuses.${summary?.guardian_status || "Not Added"}`)}
                  </span>
                </div>
              </div>
              <p className="text-xs text-slate-400">{t("alerts.guardianDesc")}</p>
            </div>

            {guardianMsg && (
              <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3.5 text-sm text-emerald-200 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{guardianMsg}</span>
              </div>
            )}

            {guardianErr && (
              <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-3.5 text-sm text-red-200">
                {guardianErr}
              </div>
            )}

            {/* Existing Guardians List with Resend & Disconnect */}
            {guardians.length > 0 && (
              <div className="space-y-2.5">
                {guardians.map((g) => (
                  <div
                    key={g.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#080e1d] p-4"
                  >
                    <div>
                      <div className="flex items-center gap-2.5 flex-wrap">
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
                ))}
              </div>
            )}

            {/* Add Guardian Form directly on Dashboard */}
            <form onSubmit={handleInviteGuardian} className="grid grid-cols-1 md:grid-cols-3 gap-3.5 pt-2 border-t border-slate-800/80">
              <div>
                <label htmlFor="dash-g-name" className="block text-xs font-medium text-slate-300 mb-1">
                  {t("alerts.guardianName")}
                </label>
                <input
                  id="dash-g-name"
                  type="text"
                  required
                  value={guardianForm.guardian_name}
                  onChange={(e) => setGuardianForm({ ...guardianForm, guardian_name: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-3.5 py-2.5 text-sm text-white focus:border-cyan-400 focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="dash-g-email" className="block text-xs font-medium text-slate-300 mb-1">
                  {t("alerts.guardianEmail")}
                </label>
                <input
                  id="dash-g-email"
                  type="email"
                  required
                  value={guardianForm.guardian_email}
                  onChange={(e) => setGuardianForm({ ...guardianForm, guardian_email: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-3.5 py-2.5 text-sm text-white focus:border-cyan-400 focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="dash-g-rel" className="block text-xs font-medium text-slate-300 mb-1">
                  {t("alerts.relationship")}
                </label>
                <input
                  id="dash-g-rel"
                  type="text"
                  required
                  value={guardianForm.relationship}
                  onChange={(e) => setGuardianForm({ ...guardianForm, relationship: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-3.5 py-2.5 text-sm text-white focus:border-cyan-400 focus:outline-none"
                />
              </div>

              <div className="md:col-span-3">
                <label className="flex items-start gap-2.5 text-xs sm:text-sm text-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={guardianForm.student_consent}
                    onChange={(e) => setGuardianForm({ ...guardianForm, student_consent: e.target.checked })}
                    className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-[#080d1a] text-cyan-500"
                  />
                  <span>{t("alerts.consentLabel")}</span>
                </label>
              </div>

              <div className="md:col-span-3">
                <button
                  type="submit"
                  disabled={guardianLoading}
                  className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-purple-600 to-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:from-purple-500 hover:to-blue-500 disabled:opacity-50"
                >
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  <span>{guardianLoading ? t("alerts.sendingInviteBtn") : t("alerts.sendInviteBtn")}</span>
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
