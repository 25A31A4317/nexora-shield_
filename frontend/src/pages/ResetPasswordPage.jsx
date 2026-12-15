import React, { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { KeyRound, ShieldCheck } from "lucide-react";
import api from "../services/api";
import { useLanguage } from "../context/LanguageContext";

export default function ResetPasswordPage() {
  const { t } = useLanguage();
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") || "";

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMessage("");
    setError("");
    if (newPassword.length < 8) {
      setError(t("auth.passwordMinLen"));
      return;
    }
    if (newPassword !== confirmPassword) {
      setError(t("auth.passwordMismatch"));
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.post("/api/auth/reset-password", {
        token,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setMessage(res.data.message);
    } catch (err) {
      setError(err.response?.data?.detail || "Password reset failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-md glass-panel rounded-2xl p-7 shadow-glow space-y-5">
        <div className="flex items-center gap-3">
          <ShieldCheck className="h-7 w-7 text-cyan-400" aria-hidden="true" />
          <h1 className="text-xl font-bold text-white">{t("auth.resetTitle")}</h1>
        </div>

        {message && (
          <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
            {message}
          </div>
        )}
        {error && (
          <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-200">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="reset-new-pw" className="block text-sm font-medium text-slate-200 mb-1.5">
              {t("auth.newPassword")}
            </label>
            <input
              id="reset-new-pw"
              type="password"
              required
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white focus:border-cyan-400 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="reset-confirm-pw" className="block text-sm font-medium text-slate-200 mb-1.5">
              {t("auth.confirmPassword")}
            </label>
            <input
              id="reset-confirm-pw"
              type="password"
              required
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white focus:border-cyan-400 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={submitting || !token}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 py-3 text-base font-semibold text-white disabled:opacity-50"
          >
            <KeyRound className="h-5 w-5" aria-hidden="true" />
            <span>{t("auth.updatePassword")}</span>
          </button>
        </form>

        <Link to="/login" className="inline-block text-sm text-cyan-300 hover:text-cyan-200">
          {t("auth.backToLogin")}
        </Link>
      </div>
    </div>
  );
}
