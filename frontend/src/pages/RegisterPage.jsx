import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ShieldCheck, UserPlus, Globe } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";

export default function RegisterPage() {
  const { register } = useAuth();
  const { t, uiLanguage, applyLanguages, voiceLanguage } = useLanguage();
  const navigate = useNavigate();
  const location = useLocation();

  const [form, setForm] = useState({
    full_name: "",
    email: location.state?.prefillEmail || "",
    password: "",
    confirm_password: "",
  });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    if (!form.full_name.trim() || !form.email.trim() || !form.password || !form.confirm_password) {
      setError(t("auth.requiredField"));
      return;
    }
    if (form.password.length < 8) {
      setError(t("auth.passwordMinLen"));
      return;
    }
    if (form.password !== form.confirm_password) {
      setError(t("auth.passwordMismatch"));
      return;
    }

    setSubmitting(true);
    try {
      await register(form);
      navigate("/login", {
        replace: true,
        state: { justRegistered: true, prefillEmail: form.email.trim() },
      });
    } catch (err) {
      setError(err.response?.data?.detail || "Registration failed. Please check your details.");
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
          <h2 className="text-xl font-semibold text-white">{t("auth.registerTitle")}</h2>
          <p className="mt-1 text-sm text-slate-400">{t("auth.registerSubtitle")}</p>

          {error && (
            <div role="alert" className="mt-4 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-200">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
            <div>
              <label htmlFor="reg-name" className="block text-sm font-medium text-slate-200 mb-1.5">
                {t("auth.fullName")}
              </label>
              <input
                id="reg-name"
                type="text"
                autoComplete="name"
                required
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                placeholder="e.g. Ananya Sharma"
              />
            </div>

            <div>
              <label htmlFor="reg-email" className="block text-sm font-medium text-slate-200 mb-1.5">
                {t("auth.email")}
              </label>
              <input
                id="reg-email"
                type="email"
                autoComplete="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                placeholder="student@college.edu"
              />
            </div>

            <div>
              <label htmlFor="reg-password" className="block text-sm font-medium text-slate-200 mb-1.5">
                {t("auth.password")}
              </label>
              <input
                id="reg-password"
                type="password"
                autoComplete="new-password"
                required
                minLength={8}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                placeholder="Minimum 8 characters"
              />
            </div>

            <div>
              <label htmlFor="reg-confirm" className="block text-sm font-medium text-slate-200 mb-1.5">
                {t("auth.confirmPassword")}
              </label>
              <input
                id="reg-confirm"
                type="password"
                autoComplete="new-password"
                required
                value={form.confirm_password}
                onChange={(e) => setForm({ ...form, confirm_password: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                placeholder="Re-enter password"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 py-3.5 text-base font-semibold text-white hover:from-blue-500 hover:to-cyan-400 disabled:opacity-60 transition-all"
            >
              <UserPlus className="h-5 w-5" aria-hidden="true" />
              <span>{submitting ? "..." : t("auth.registerBtn")}</span>
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-slate-400">
            {t("auth.hasAccountPrompt")}{" "}
            <Link to="/login" className="font-semibold text-cyan-300 hover:text-cyan-200">
              {t("auth.loginBtn")}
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
