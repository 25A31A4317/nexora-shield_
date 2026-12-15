import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Globe, LogIn, ShieldCheck, UserPlus } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";

export default function LoginPage() {
  const { login } = useAuth();
  const { t, uiLanguage, applyLanguages, voiceLanguage } = useLanguage();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState(location.state?.prefillEmail || "");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [offerCreateAccount, setOfferCreateAccount] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const justRegistered = Boolean(location.state?.justRegistered);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setOfferCreateAccount(false);

    if (!email.trim() || !password) {
      setError(t("auth.requiredField"));
      return;
    }

    setSubmitting(true);
    try {
      const loggedInUser = await login(email.trim(), password);
      if (loggedInUser.role === "admin") {
        navigate("/admin", { replace: true });
      } else if (!loggedInUser.profile_completed) {
        navigate("/profile", { replace: true });
      } else {
        navigate("/dashboard", { replace: true });
      }
    } catch (err) {
      const code = err.response?.data?.code;
      if (code === "ACCOUNT_NOT_FOUND") {
        setOfferCreateAccount(true);
        setError(t("auth.unregisteredPrompt"));
      } else if (code === "INVALID_CREDENTIALS") {
        setError(t("auth.invalidCredentials"));
      } else {
        setError(err.response?.data?.detail || t("auth.invalidCredentials"));
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col justify-center items-center px-4 py-10">
      <div className="w-full max-w-md space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-cyan-500/20 border border-cyan-400/40 shadow-glow">
              <ShieldCheck className="h-6 w-6 text-cyan-300" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-wider text-white">{t("brandName")}</h1>
              <p className="text-xs text-slate-400">{t("brandTagline")}</p>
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

        <div className="glass-panel rounded-2xl p-7 shadow-glow">
          <h2 className="text-xl font-semibold text-white">{t("auth.loginTitle")}</h2>
          <p className="mt-1 text-sm text-slate-400">{t("auth.loginSubtitle")}</p>

          {justRegistered && (
            <div role="status" className="mt-4 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
              {t("auth.registrationSuccess")}
            </div>
          )}

          {error && (
            <div role="alert" className="mt-4 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-200 space-y-3">
              <p>{error}</p>
              {offerCreateAccount && (
                <button
                  type="button"
                  onClick={() => navigate("/register", { state: { prefillEmail: email.trim() } })}
                  className="inline-flex items-center gap-2 rounded-lg bg-cyan-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-cyan-500"
                >
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  <span>{t("auth.createAccountNow")}</span>
                </button>
              )}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
            <div>
              <label htmlFor="login-email" className="block text-sm font-medium text-slate-200 mb-1.5">
                {t("auth.email")}
              </label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                placeholder="student@college.edu"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label htmlFor="login-password" className="block text-sm font-medium text-slate-200">
                  {t("auth.password")}
                </label>
                <Link to="/forgot-password" className="text-xs font-medium text-cyan-300 hover:text-cyan-200">
                  {t("auth.forgotLink")}
                </Link>
              </div>
              <input
                id="login-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                placeholder="Enter your password"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 py-3.5 text-base font-semibold text-white hover:from-blue-500 hover:to-cyan-400 disabled:opacity-60 transition-all"
            >
              <LogIn className="h-5 w-5" aria-hidden="true" />
              <span>{submitting ? "..." : t("auth.loginBtn")}</span>
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-slate-400">
            {t("auth.noAccountPrompt")}{" "}
            <Link to="/register" className="font-semibold text-cyan-300 hover:text-cyan-200">
              {t("auth.registerBtn")}
            </Link>
          </p>
        </div>

        <div className="flex justify-center gap-4 text-xs text-slate-500">
          <Link to="/privacy" className="hover:text-cyan-300">
            {t("legal.privacyLink")}
          </Link>
          <span>•</span>
          <Link to="/terms" className="hover:text-cyan-300">
            {t("legal.termsLink")}
          </Link>
        </div>
      </div>
    </div>
  );
}
