import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Mail, ShieldCheck } from "lucide-react";
import api from "../services/api";
import { useLanguage } from "../context/LanguageContext";

export default function ForgotPasswordPage() {
  const { t } = useLanguage();
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMessage("");
    setError("");
    if (!email.trim()) {
      setError(t("auth.requiredField"));
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.post("/api/auth/forgot-password", { email: email.trim() });
      setMessage(res.data.message);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to process password reset request.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-md glass-panel rounded-2xl p-7 shadow-glow space-y-5">
        <div className="flex items-center gap-3">
          <ShieldCheck className="h-7 w-7 text-cyan-400" aria-hidden="true" />
          <h1 className="text-xl font-bold text-white">{t("auth.forgotTitle")}</h1>
        </div>
        <p className="text-sm text-slate-400">{t("auth.forgotSubtitle")}</p>

        {message && (
          <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
            {message}
          </div>
        )}
        {error && (
          <div role="alert" className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="forgot-email" className="block text-sm font-medium text-slate-200 mb-1.5">
              {t("auth.email")}
            </label>
            <input
              id="forgot-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white focus:border-cyan-400 focus:outline-none"
              placeholder="student@college.edu"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 py-3 text-base font-semibold text-white hover:from-blue-500 hover:to-cyan-400 disabled:opacity-60"
          >
            <Mail className="h-5 w-5" aria-hidden="true" />
            <span>{t("auth.sendResetLink")}</span>
          </button>
        </form>

        <Link to="/login" className="inline-flex items-center gap-2 text-sm text-cyan-300 hover:text-cyan-200">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>{t("auth.backToLogin")}</span>
        </Link>
      </div>
    </div>
  );
}
