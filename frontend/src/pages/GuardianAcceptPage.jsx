import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CheckCircle2, Globe, ShieldAlert, ShieldCheck } from "lucide-react";
import api from "../services/api";
import { useLanguage } from "../context/LanguageContext";

export default function GuardianAcceptPage() {
  const { t, uiLanguage, voiceLanguage, applyLanguages } = useLanguage();
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") || "";
  const [status, setStatus] = useState("loading"); // loading | success | error
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) {
      setStatus("error");
      setError("missing_token");
      return;
    }
    api
      .post("/api/guardian/accept", { token })
      .then((res) => {
        setData(res.data);
        setStatus("success");
      })
      .catch((err) => {
        setError(err.response?.data?.detail || "verify_failed");
        setStatus("error");
      });
  }, [token]);

  const errorText =
    error === "missing_token"
      ? t("guardianAccept.errMissingToken")
      : error === "verify_failed"
      ? t("guardianAccept.errVerify")
      : error;

  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-lg glass-panel rounded-2xl p-8 text-center space-y-5 shadow-glow">
        <div className="flex justify-end">
          <button
            type="button"
            onClick={() => applyLanguages(uiLanguage === "en" ? "te" : "en", voiceLanguage)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/90 px-3 py-1.5 text-xs font-medium text-cyan-200 hover:border-cyan-400/50"
          >
            <Globe className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{uiLanguage === "en" ? "తెలుగు" : "English"}</span>
          </button>
        </div>

        <div className="flex justify-center">
          <ShieldCheck className="h-12 w-12 text-cyan-400" aria-hidden="true" />
        </div>
        <h1 className="text-2xl font-bold text-white">{t("guardianAccept.title")}</h1>

        {status === "loading" && <p className="text-slate-300">{t("guardianAccept.loading")}</p>}

        {status === "success" && (
          <div className="space-y-3 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-5 text-left">
            <div className="flex items-center gap-2 text-emerald-300 font-semibold">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
              <span>{t("guardianAccept.acceptedTitle")}</span>
            </div>
            <p className="text-sm text-slate-200">
              {t("guardianAccept.acceptedMessage")}
            </p>
            {data?.student_name && (
              <p className="text-xs text-slate-400">
                {t("guardianAccept.protectedStudent")}: {data.student_name}
              </p>
            )}
          </div>
        )}

        {status === "error" && (
          <div className="space-y-3 rounded-xl border border-red-500/40 bg-red-500/10 p-5 text-left">
            <div className="flex items-center gap-2 text-red-300 font-semibold">
              <ShieldAlert className="h-5 w-5" aria-hidden="true" />
              <span>{t("guardianAccept.errorTitle")}</span>
            </div>
            <p className="text-sm text-red-200">{errorText}</p>
          </div>
        )}

        <Link
          to="/login"
          className="inline-block rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-5 py-2.5 text-sm font-medium text-cyan-200 hover:bg-cyan-500/25"
        >
          {t("guardianAccept.goToLogin")}
        </Link>
      </div>
    </div>
  );
}
