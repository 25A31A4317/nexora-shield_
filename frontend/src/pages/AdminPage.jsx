import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, Globe, LogOut, Shield, X } from "lucide-react";
import api from "../services/api";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";

export default function AdminPage() {
  const { logout } = useAuth();
  const { t, uiLanguage, voiceLanguage, applyLanguages } = useLanguage();
  const navigate = useNavigate();
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadOverview = useCallback(async () => {
    try {
      const res = await api.get("/api/admin/overview");
      setOverview(res.data);
      setError("");
    } catch (err) {
      setError(err.response?.data?.detail || t("admin.accessDenied"));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const handleModerate = async (reportId, status) => {
    setError("");
    try {
      await api.patch(`/api/admin/reports/${reportId}`, {
        moderation_status: status,
        admin_notes: `Reviewed by NEXORA admin (${status})`,
      });
      await loadOverview();
    } catch (err) {
      setError(err.response?.data?.detail || t("admin.errModerate"));
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen px-4 py-8 sm:px-8 max-w-6xl mx-auto space-y-8">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-cyan-500/20 pb-5">
        <div className="flex items-center gap-3">
          <Shield className="h-8 w-8 text-cyan-400" aria-hidden="true" />
          <div>
            <h1 className="text-2xl font-bold text-white">{t("admin.title")}</h1>
            <p className="text-sm text-slate-400">{t("admin.subtitle")}</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => applyLanguages(uiLanguage === "en" ? "te" : "en", voiceLanguage)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900/90 px-3.5 py-2.5 text-sm font-medium text-cyan-200 hover:border-cyan-400/50"
          >
            <Globe className="h-4 w-4" aria-hidden="true" />
            <span>{uiLanguage === "en" ? "తెలుగు" : "English"}</span>
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm font-semibold text-red-200"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            <span>{t("nav.logout")}</span>
          </button>
        </div>
      </header>

      {error && (
        <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-red-200">
          {error}
        </div>
      )}

      {loading ? (
        <div className="glass-panel rounded-2xl p-6 text-slate-400">{t("admin.loading")}</div>
      ) : (
        overview && (
          <div className="space-y-8">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="glass-panel rounded-xl p-5">
                <div className="text-xs text-slate-400">{t("admin.registeredStudents")}</div>
                <div className="mt-1 text-3xl font-bold text-white">{overview.registered_students_count}</div>
              </div>
              <div className="glass-panel rounded-xl p-5">
                <div className="text-xs text-slate-400">{t("admin.completedProfiles")}</div>
                <div className="mt-1 text-3xl font-bold text-cyan-300">{overview.completed_profiles_count}</div>
              </div>
              <div className="glass-panel rounded-xl p-5">
                <div className="text-xs text-slate-400">{t("admin.activeScanners")}</div>
                <div className="mt-1 text-3xl font-bold text-emerald-300">{overview.connected_scanners_count}</div>
              </div>
              <div className="glass-panel rounded-xl p-5">
                <div className="text-xs text-slate-400">{t("admin.systemHealth")}</div>
                <div className="mt-1 text-2xl font-bold uppercase text-emerald-400">
                  {overview.system_health === "healthy" ? t("admin.healthy") : overview.system_health}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <section className="glass-panel rounded-2xl p-6 space-y-3">
                <h2 className="text-lg font-semibold text-white">{t("admin.integrationStatus")}</h2>
                <div className="space-y-2 text-sm">
                  {Object.entries(overview.integration_status).map(([key, val]) => (
                    <div key={key} className="flex justify-between border-b border-slate-800 pb-2">
                      <span className="text-slate-300">{t(`admin.integrationNames.${key}`)}</span>
                      <span className={val ? "text-emerald-300 font-semibold" : "text-amber-300 font-semibold"}>
                        {val ? t("admin.configured") : t("admin.notConfigured")}
                      </span>
                    </div>
                  ))}
                </div>
              </section>

              <section className="glass-panel rounded-2xl p-6 space-y-3">
                <h2 className="text-lg font-semibold text-white">{t("admin.riskDistribution")}</h2>
                {Object.keys(overview.risk_statistics).length === 0 ? (
                  <p className="text-sm text-slate-400">{t("admin.noAlerts")}</p>
                ) : (
                  <div className="space-y-2 text-sm">
                    {Object.entries(overview.risk_statistics).map(([cat, count]) => (
                      <div key={cat} className="flex justify-between border-b border-slate-800 pb-2">
                        <span className="text-slate-200">{t(`statuses.${cat}`)}</span>
                        <span className="font-bold text-cyan-300">{count}</span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>

            <section className="glass-panel rounded-2xl p-6 space-y-4">
              <h2 className="text-lg font-semibold text-white">{t("admin.moderationTitle")}</h2>
              {overview.community_reports.length === 0 ? (
                <p className="text-sm text-slate-400">{t("admin.noReports")}</p>
              ) : (
                <div className="space-y-3">
                  {overview.community_reports.map((rep) => (
                    <div key={rep.id} className="rounded-xl border border-slate-800 bg-[#080e1d] p-4 flex flex-wrap items-center justify-between gap-4">
                      <div className="space-y-1">
                        <div className="font-semibold text-white">
                          {rep.reported_company || t("admin.unknownCompany")} ({rep.reported_domain || t("admin.noDomain")}) —{" "}
                          <span className="text-cyan-300 text-xs">
                            {t(`admin.moderationStatuses.${rep.moderation_status}`)}
                          </span>
                        </div>
                        <p className="text-sm text-slate-300">{rep.description}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleModerate(rep.id, "approved")}
                          className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-medium text-emerald-200"
                        >
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{t("admin.approve")}</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleModerate(rep.id, "rejected")}
                          className="inline-flex items-center gap-1 rounded-lg border border-red-500/40 bg-red-500/15 px-3 py-1.5 text-xs font-medium text-red-200"
                        >
                          <X className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{t("admin.reject")}</span>
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )
      )}
    </div>
  );
}
