import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertOctagon,
  AlertTriangle,
  ArrowLeft,
  Building2,
  CheckCircle2,
  Clock,
  CreditCard,
  Link2,
  Paperclip,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import api from "../services/api";
import { useLanguage } from "../context/LanguageContext";
import VoiceExplanationControls from "../components/VoiceExplanationControls";

function SignalCard({ icon: Icon, title, detected, children, detectedLabel, noneLabel }) {
  return (
    <div
      className={`rounded-xl border p-4 space-y-2 ${
        detected ? "border-red-500/40 bg-red-950/20" : "border-slate-800 bg-[#080e1d]"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Icon className={`h-4 w-4 ${detected ? "text-red-400" : "text-emerald-400"}`} aria-hidden="true" />
          <span>{title}</span>
        </div>
        <span
          className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
            detected
              ? "border-red-500/50 bg-red-500/15 text-red-200"
              : "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
          }`}
        >
          {detected ? detectedLabel : noneLabel}
        </span>
      </div>
      {children}
    </div>
  );
}

export default function AlertDetailPage() {
  const { alertId } = useParams();
  const { t, uiLanguage } = useLanguage();
  const [alert, setAlert] = useState(null);
  const [explainLang, setExplainLang] = useState(uiLanguage);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setExplainLang(uiLanguage);
  }, [uiLanguage]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .get(`/api/alerts/${alertId}`)
      .then((res) => {
        if (active) {
          setAlert(res.data);
          setError("");
        }
      })
      .catch((err) => {
        if (active) {
          setError(err.response?.data?.detail || t("alertDetail.notFound"));
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [alertId, t]);

  if (loading) {
    return <div className="glass-panel rounded-2xl p-8 text-slate-300">{t("alertDetail.loading")}</div>;
  }

  if (error || !alert) {
    return (
      <div className="space-y-4">
        <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-6 text-red-200">
          {error || t("alertDetail.notFound")}
        </div>
        <Link to="/offers?tab=scanner" className="inline-flex items-center gap-2 text-sm text-cyan-300 hover:text-cyan-200">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>{t("nav.emailOffers")}</span>
        </Link>
      </div>
    );
  }

  const isUnsafe = alert.risk_category === "High Risk";
  const isSuspicious =
    alert.risk_category === "Suspicious" || alert.risk_category === "Needs Verification";

  const bannerTheme = isUnsafe
    ? "border-red-500/70 bg-red-950/40 shadow-glow-danger"
    : isSuspicious
    ? "border-orange-500/60 bg-orange-950/30"
    : "border-emerald-500/50 bg-emerald-950/25";

  const overallLabel = isUnsafe
    ? t("alertDetail.overallUnsafe")
    : isSuspicious
    ? t("alertDetail.overallSuspicious")
    : t("alertDetail.overallLowRisk");

  const reasons = explainLang === "te" ? alert.reasons_te : alert.reasons_en;
  const recAction = explainLang === "te" ? alert.recommended_action_te : alert.recommended_action_en;
  const fullExplanation = explainLang === "te" ? alert.explanation_te : alert.explanation_en;
  const verDetails =
    explainLang === "te"
      ? alert.company_verification_details_te
      : alert.company_verification_details_en;

  const sig = alert.signal_details || {};
  const suspiciousLinks = sig.suspicious_links || [];
  const attachmentNames = sig.attachment_names || [];
  const suspiciousAttachments = sig.suspicious_attachments || [];
  const linksOrAttFlag = suspiciousLinks.length > 0 || suspiciousAttachments.length > 0;
  const feeFlag = Boolean(sig.fee_request_detected || sig.payment_channel_detected);
  const promiseFlag = Boolean(sig.unrealistic_promise_detected);
  const urgencyFlag = Boolean(sig.urgency_detected);
  const otherFlags = [
    sig.credential_request_detected && t("alertDetail.otpCredsFlag"),
    sig.guaranteed_selection_detected && t("alertDetail.guaranteedSelectionFlag"),
    sig.domain_mismatch_detected && t("alertDetail.domainMismatchFlag"),
    sig.thread_followup_detected && t("alertDetail.threadFollowupFlag"),
  ].filter(Boolean);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/offers?tab=scanner"
          className="inline-flex items-center gap-2 text-sm font-medium text-cyan-300 hover:text-cyan-200"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>{t("nav.emailOffers")}</span>
        </Link>
        <Link
          to="/dashboard"
          className="inline-flex items-center gap-2 text-sm font-medium text-slate-300 hover:text-white"
        >
          <span>{t("alertDetail.backToDashboard")}</span>
        </Link>
      </div>

      {/* Truecaller-Style Risk Banner */}
      <section className={`rounded-2xl border-2 p-6 space-y-4 ${bannerTheme}`}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3.5">
            {isUnsafe ? (
              <AlertOctagon className="h-9 w-9 text-red-400 shrink-0 mt-0.5" aria-hidden="true" />
            ) : isSuspicious ? (
              <AlertTriangle className="h-9 w-9 text-orange-400 shrink-0 mt-0.5" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="h-9 w-9 text-emerald-400 shrink-0 mt-0.5" aria-hidden="true" />
            )}
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <span
                  className={`rounded-full px-3 py-1 text-xs font-extrabold tracking-wider ${
                    isUnsafe
                      ? "bg-red-600 text-white"
                      : isSuspicious
                      ? "bg-orange-500 text-white"
                      : "bg-emerald-600 text-white"
                  }`}
                >
                  {overallLabel}
                </span>
                <span className="text-xs font-semibold text-slate-200">
                  {t(`statuses.${alert.risk_category}`)}
                </span>
              </div>
              <h1 className="text-xl sm:text-2xl font-bold text-white">{alert.subject}</h1>
              <p className="text-xs text-slate-300">
                {t("alerts.detectedAtLabel")}: {new Date(alert.detected_at).toLocaleString()}
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-slate-700/80 bg-[#080e1d]/90 px-5 py-3 text-center">
            <div className="text-[11px] text-slate-400">{t("alertDetail.riskScoreOutOf100")}</div>
            <div
              className={`text-3xl font-extrabold ${
                isUnsafe ? "text-red-400" : isSuspicious ? "text-orange-400" : "text-emerald-400"
              }`}
            >
              {alert.risk_score}
              <span className="text-sm font-normal text-slate-400">/100</span>
            </div>
          </div>
        </div>

        {/* Language Switch + Voice */}
        <div className="flex flex-wrap items-center justify-between gap-4 pt-2 border-t border-white/10">
          <VoiceExplanationControls text={fullExplanation} lang={explainLang} />

          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-300">{t("alerts.explanationLangLabel")}:</span>
            <div className="inline-flex rounded-lg border border-slate-700 bg-[#080d1a] p-0.5">
              <button
                type="button"
                onClick={() => setExplainLang("en")}
                className={`px-2.5 py-1 text-xs font-medium rounded-md ${
                  explainLang === "en" ? "bg-cyan-600 text-white" : "text-slate-300"
                }`}
              >
                English
              </button>
              <button
                type="button"
                onClick={() => setExplainLang("te")}
                className={`px-2.5 py-1 text-xs font-medium rounded-md ${
                  explainLang === "te" ? "bg-cyan-600 text-white" : "text-slate-300"
                }`}
              >
                తెలుగు
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Why Considered Unsafe */}
      <section className="glass-panel rounded-2xl p-6 space-y-3">
        <div className="flex items-center gap-2 text-lg font-semibold text-white">
          <ShieldAlert className="h-5 w-5 text-cyan-400" aria-hidden="true" />
          <h2>{t("alertDetail.whyUnsafeTitle")}</h2>
        </div>
        <ul className="list-disc list-inside space-y-1.5 text-sm text-slate-200">
          {reasons.map((r, idx) => (
            <li key={idx}>{r}</li>
          ))}
        </ul>
      </section>

      {/* Sender & Company Verification */}
      <section className="glass-panel rounded-2xl p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-lg font-semibold text-white">
            <Building2 className="h-5 w-5 text-cyan-400" aria-hidden="true" />
            <h2>{t("alertDetail.senderInfoTitle")}</h2>
          </div>
          <span className="rounded-full border border-cyan-500/40 bg-cyan-500/10 px-3 py-1 text-xs font-semibold text-cyan-200">
            {t(`statuses.${alert.company_verification_status}`)}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 rounded-xl border border-slate-800 bg-[#080e1d] p-4 text-sm">
          <div>
            <div className="text-xs text-slate-400">{t("alertDetail.senderLabel")}</div>
            <div className="mt-0.5 font-medium text-white break-all">
              {alert.sender_name ? `${alert.sender_name} ` : ""}
              {alert.sender_email ? `<${alert.sender_email}>` : "—"}
            </div>
          </div>
          <div>
            <div className="text-xs text-slate-400">{t("alertDetail.claimedCompanyLabel")}</div>
            <div className="mt-0.5 font-medium text-white">{alert.claimed_company || "—"}</div>
          </div>
        </div>

        <ul className="list-disc list-inside space-y-1 text-xs text-slate-300">
          {verDetails.map((d, idx) => (
            <li key={idx}>{d}</li>
          ))}
        </ul>
      </section>

      {/* Structured Detection Signals */}
      <section className="glass-panel rounded-2xl p-6 space-y-4">
        <h2 className="text-lg font-semibold text-white">{t("alertDetail.signalsTitle")}</h2>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <SignalCard
            icon={CreditCard}
            title={t("alertDetail.feeRequestsTitle")}
            detected={feeFlag}
            detectedLabel={t("alertDetail.detected")}
            noneLabel={t("alertDetail.noneDetected")}
          />

          <SignalCard
            icon={TrendingUp}
            title={t("alertDetail.unrealisticPromisesTitle")}
            detected={promiseFlag}
            detectedLabel={t("alertDetail.detected")}
            noneLabel={t("alertDetail.noneDetected")}
          />

          <SignalCard
            icon={Clock}
            title={t("alertDetail.urgencyTitle")}
            detected={urgencyFlag}
            detectedLabel={t("alertDetail.detected")}
            noneLabel={t("alertDetail.noneDetected")}
          />

          <SignalCard
            icon={Link2}
            title={t("alertDetail.linksAttachmentsTitle")}
            detected={linksOrAttFlag}
            detectedLabel={t("alertDetail.detected")}
            noneLabel={t("alertDetail.noneDetected")}
          >
            {suspiciousLinks.length > 0 && (
              <div className="text-xs text-red-200 space-y-1 pt-1">
                <div className="font-semibold">{t("alertDetail.suspiciousLinksList")}:</div>
                {suspiciousLinks.map((u, idx) => (
                  <div key={idx} className="break-all font-mono text-[11px] bg-black/30 rounded px-2 py-1">
                    {u}
                  </div>
                ))}
              </div>
            )}
            {attachmentNames.length > 0 && (
              <div className="text-xs text-slate-300 pt-1 flex items-center gap-1.5 flex-wrap">
                <Paperclip className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
                <span>{t("alertDetail.attachmentsList")}: {attachmentNames.join(", ")}</span>
              </div>
            )}
            {suspiciousAttachments.length > 0 && (
              <div className="text-xs text-red-300 font-semibold">
                {t("alertDetail.suspiciousAttachmentsList")}: {suspiciousAttachments.join(", ")}
              </div>
            )}
          </SignalCard>
        </div>

        {/* Other Warning Signs */}
        <div className="rounded-xl border border-slate-800 bg-[#080e1d] p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-white">{t("alertDetail.otherSignsTitle")}</span>
            <span className="text-xs text-slate-400">
              {otherFlags.length > 0 ? t("alertDetail.detected") : t("alertDetail.noneDetected")}
            </span>
          </div>
          {otherFlags.length > 0 && (
            <ul className="list-disc list-inside space-y-1 text-xs text-amber-200">
              {otherFlags.map((flag, idx) => (
                <li key={idx}>{flag}</li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {/* Recommendations */}
      <section className="rounded-2xl border border-blue-500/40 bg-blue-950/25 p-6 space-y-2">
        <div className="flex items-center gap-2 text-lg font-semibold text-blue-200">
          <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          <h2>{t("alertDetail.recommendationsTitle")}</h2>
        </div>
        <p className="text-sm text-slate-100 leading-relaxed">{recAction}</p>
      </section>
    </div>
  );
}
