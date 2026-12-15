import React from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Globe, ShieldCheck } from "lucide-react";
import { useLanguage } from "../context/LanguageContext";

export default function PrivacyPolicyPage() {
  const { t, uiLanguage, voiceLanguage, applyLanguages } = useLanguage();

  return (
    <div className="min-h-screen px-4 py-10 flex justify-center">
      <div className="w-full max-w-3xl glass-panel rounded-2xl p-7 sm:p-10 space-y-6 shadow-glow">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-cyan-500/20 pb-4">
          <div className="flex items-center gap-3">
            <ShieldCheck className="h-8 w-8 text-cyan-400" aria-hidden="true" />
            <div>
              <h1 className="text-2xl font-bold text-white">{t("legal.privacyTitle")}</h1>
              <p className="text-xs text-slate-400">{t("legal.privacyUpdated")}</p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => applyLanguages(uiLanguage === "en" ? "te" : "en", voiceLanguage)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/90 px-3 py-1.5 text-xs font-medium text-cyan-200 hover:border-cyan-400/50"
          >
            <Globe className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{uiLanguage === "en" ? "తెలుగు" : "English"}</span>
          </button>
        </div>

        <p className="text-sm text-slate-300 leading-relaxed">{t("legal.privacyIntro")}</p>

        <div className="space-y-5 text-sm text-slate-200 leading-relaxed">
          <section className="space-y-1.5">
            <h2 className="text-base font-semibold text-cyan-200">{t("legal.privacyPoint1Title")}</h2>
            <p className="text-slate-300">{t("legal.privacyPoint1Body")}</p>
          </section>
          <section className="space-y-1.5">
            <h2 className="text-base font-semibold text-cyan-200">{t("legal.privacyPoint2Title")}</h2>
            <p className="text-slate-300">{t("legal.privacyPoint2Body")}</p>
          </section>
          <section className="space-y-1.5">
            <h2 className="text-base font-semibold text-cyan-200">{t("legal.privacyPoint3Title")}</h2>
            <p className="text-slate-300">{t("legal.privacyPoint3Body")}</p>
          </section>
        </div>

        <div className="pt-4 border-t border-slate-800 flex items-center justify-between">
          <Link to="/login" className="inline-flex items-center gap-2 text-sm text-cyan-300 hover:text-cyan-200">
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>{t("legal.backHome")}</span>
          </Link>
          <Link to="/terms" className="text-sm text-slate-400 hover:text-cyan-200">
            {t("legal.termsLink")}
          </Link>
        </div>
      </div>
    </div>
  );
}
