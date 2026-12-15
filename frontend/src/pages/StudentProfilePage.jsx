import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BellOff, BellRing, FileText, Globe, KeyRound, LogOut, Save, Trash2, Upload, UserCheck } from "lucide-react";
import api from "../services/api";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { useNotifications } from "../context/NotificationContext";

export default function StudentProfilePage() {
  const { user, refreshUser, logout } = useAuth();
  const { t, uiLanguage, voiceLanguage, applyLanguages } = useLanguage();
  const {
    browserPermission,
    pushStatus,
    pushBusy,
    pushError,
    enableSystemNotifications,
    disableSystemNotifications,
  } = useNotifications();
  const navigate = useNavigate();

  const [profile, setProfile] = useState({
    full_name: "",
    email: "",
    phone_number: "",
    college_name: "",
    university_name: "",
    department: "",
    course: "",
    year_of_study: "",
    student_id: "",
    skills: "",
    interests: "",
    resume_filename: null,
    resume_uploaded_at: null,
  });

  const [prefs, setPrefs] = useState({
    ui_language: uiLanguage,
    voice_language: voiceLanguage,
  });

  const [pwForm, setPwForm] = useState({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });

  const [loading, setLoading] = useState(true);
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMsg, setProfileMsg] = useState("");
  const [profileErr, setProfileErr] = useState("");
  const [uploadingResume, setUploadingResume] = useState(false);
  const [resumeMsg, setResumeMsg] = useState("");
  const [resumeErr, setResumeErr] = useState("");

  const [prefMsg, setPrefMsg] = useState("");
  const [prefErr, setPrefErr] = useState("");

  const [pwMsg, setPwMsg] = useState("");
  const [pwErr, setPwErr] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([api.get("/api/profile"), api.get("/api/profile/preferences")])
      .then(([profRes, prefRes]) => {
        if (!active) return;
        setProfile({
          full_name: profRes.data.full_name || "",
          email: profRes.data.email || "",
          phone_number: profRes.data.phone_number || "",
          college_name: profRes.data.college_name || "",
          university_name: profRes.data.university_name || "",
          department: profRes.data.department || "",
          course: profRes.data.course || "",
          year_of_study: profRes.data.year_of_study || "",
          student_id: profRes.data.student_id || "",
          skills: profRes.data.skills || "",
          interests: profRes.data.interests || "",
          resume_filename: profRes.data.resume_filename || null,
          resume_uploaded_at: profRes.data.resume_uploaded_at || null,
        });
        setPrefs({
          ui_language: prefRes.data.ui_language || "en",
          voice_language: prefRes.data.voice_language || "en",
        });
      })
      .catch(() => {
        if (active) setProfileErr("Could not load profile details.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setProfileMsg("");
    setProfileErr("");

    const required = [
      "full_name",
      "email",
      "phone_number",
      "college_name",
      "university_name",
      "department",
      "course",
      "year_of_study",
    ];
    for (const key of required) {
      if (!profile[key]?.trim()) {
        setProfileErr(t("auth.requiredField"));
        return;
      }
    }

    const wasCompleted = Boolean(user?.profile_completed);
    setSavingProfile(true);
    try {
      const savedRes = await api.put("/api/profile", profile);
      // Re-fetch profile from backend to verify persistence
      const verifiedRes = await api.get("/api/profile");
      setProfile({
        full_name: verifiedRes.data.full_name || savedRes.data.full_name,
        email: verifiedRes.data.email || savedRes.data.email,
        phone_number: verifiedRes.data.phone_number || "",
        college_name: verifiedRes.data.college_name || "",
        university_name: verifiedRes.data.university_name || "",
        department: verifiedRes.data.department || "",
        course: verifiedRes.data.course || "",
        year_of_study: verifiedRes.data.year_of_study || "",
        student_id: verifiedRes.data.student_id || "",
        skills: verifiedRes.data.skills || "",
        interests: verifiedRes.data.interests || "",
        resume_filename: verifiedRes.data.resume_filename || null,
        resume_uploaded_at: verifiedRes.data.resume_uploaded_at || null,
      });
      await refreshUser();
      setProfileMsg(t("profile.saveSuccess"));
      if (!wasCompleted) {
        navigate("/dashboard", { replace: true });
      }
    } catch (err) {
      const detail = err.response?.data?.detail;
      setProfileErr(
        Array.isArray(detail) ? detail[0]?.msg || "Validation failed." : detail || "Could not save profile."
      );
    } finally {
      setSavingProfile(false);
    }
  };

  const handleSavePreferences = async (e) => {
    e.preventDefault();
    setPrefMsg("");
    setPrefErr("");
    try {
      const res = await api.put("/api/profile/preferences", prefs);
      applyLanguages(res.data.ui_language, res.data.voice_language);
      await refreshUser();
      setPrefMsg(t("profile.preferencesSaved"));
    } catch (err) {
      setPrefErr(err.response?.data?.detail || "Could not update preferences.");
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPwMsg("");
    setPwErr("");
    if (pwForm.new_password.length < 8) {
      setPwErr(t("auth.passwordMinLen"));
      return;
    }
    if (pwForm.new_password !== pwForm.confirm_password) {
      setPwErr(t("auth.passwordMismatch"));
      return;
    }
    try {
      await api.post("/api/auth/change-password", pwForm);
      setPwForm({ current_password: "", new_password: "", confirm_password: "" });
      setPwMsg(t("profile.passwordUpdated"));
    } catch (err) {
      setPwErr(err.response?.data?.detail || "Could not change password.");
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const handleResumeUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setResumeMsg("");
    setResumeErr("");
    setUploadingResume(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await api.post("/api/profile/resume", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setProfile((prev) => ({
        ...prev,
        resume_filename: res.data.resume_filename || null,
        resume_uploaded_at: res.data.resume_uploaded_at || null,
      }));
      setResumeMsg(t("profile.resumeUploadSuccess"));
    } catch (err) {
      setResumeErr(err.response?.data?.detail || "Could not upload resume.");
    } finally {
      setUploadingResume(false);
      e.target.value = "";
    }
  };

  const handleRemoveResume = async () => {
    setResumeMsg("");
    setResumeErr("");
    try {
      const res = await api.delete("/api/profile/resume");
      setProfile((prev) => ({
        ...prev,
        resume_filename: res.data.resume_filename || null,
        resume_uploaded_at: res.data.resume_uploaded_at || null,
      }));
      setResumeMsg(t("profile.resumeRemoved"));
    } catch (err) {
      setResumeErr(err.response?.data?.detail || "Could not remove resume.");
    }
  };

  if (loading) {
    return <div className="glass-panel rounded-2xl p-8 text-slate-400">Loading profile...</div>;
  }

  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <div className="flex items-center gap-3">
          <UserCheck className="h-7 w-7 text-cyan-400" aria-hidden="true" />
          <h1 className="text-3xl font-bold text-white">{t("profile.title")}</h1>
        </div>
        <p className="text-base text-slate-400">{t("profile.subtitle")}</p>
      </header>

      {user && !user.profile_completed && (
        <div role="status" className="rounded-xl border border-cyan-400/50 bg-cyan-500/15 p-4 text-sm font-medium text-cyan-100">
          {t("profile.mandatoryNotice")}
        </div>
      )}

      {user?.profile_completed && (
        <section className="glass-panel rounded-2xl p-6 space-y-4">
          <h2 className="text-lg font-semibold text-white">{t("profile.academicSummaryTitle")}</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
            <div className="rounded-xl border border-slate-800 bg-[#080e1d] p-3.5">
              <div className="text-xs text-slate-400">{t("profile.collegeName")}</div>
              <div className="mt-1 font-semibold text-white truncate">{profile.college_name}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-[#080e1d] p-3.5">
              <div className="text-xs text-slate-400">{t("profile.universityName")}</div>
              <div className="mt-1 font-semibold text-white truncate">{profile.university_name}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-[#080e1d] p-3.5">
              <div className="text-xs text-slate-400">{t("profile.course")}</div>
              <div className="mt-1 font-semibold text-white truncate">
                {profile.course} ({profile.year_of_study})
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-[#080e1d] p-3.5">
              <div className="text-xs text-slate-400">{t("profile.department")}</div>
              <div className="mt-1 font-semibold text-white truncate">{profile.department}</div>
            </div>
          </div>
          {(profile.skills || profile.interests) && (
            <div className="flex flex-wrap gap-2 pt-1">
              {profile.skills
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean)
                .map((skill, idx) => (
                  <span
                    key={`sk-${idx}`}
                    className="rounded-full border border-cyan-500/35 bg-cyan-500/10 px-3 py-1 text-xs font-medium text-cyan-200"
                  >
                    {skill}
                  </span>
                ))}
              {profile.interests
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean)
                .map((item, idx) => (
                  <span
                    key={`int-${idx}`}
                    className="rounded-full border border-purple-500/35 bg-purple-500/10 px-3 py-1 text-xs font-medium text-purple-200"
                  >
                    {item}
                  </span>
                ))}
            </div>
          )}
        </section>
      )}

      {/* Academic Profile Form */}
      <section className="glass-panel rounded-2xl p-6 sm:p-8 space-y-6">
        {profileMsg && (
          <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-4 text-sm text-emerald-200">
            {profileMsg}
          </div>
        )}
        {profileErr && (
          <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
            {profileErr}
          </div>
        )}

        <form onSubmit={handleSaveProfile} className="grid grid-cols-1 md:grid-cols-2 gap-5" noValidate>
          {[
            { key: "full_name", label: t("profile.fullName"), type: "text", required: true },
            { key: "email", label: t("profile.email"), type: "email", required: true },
            { key: "phone_number", label: t("profile.phoneNumber"), type: "tel", required: true },
            { key: "college_name", label: t("profile.collegeName"), type: "text", required: true },
            { key: "university_name", label: t("profile.universityName"), type: "text", required: true },
            { key: "department", label: t("profile.department"), type: "text", required: true },
            { key: "course", label: t("profile.course"), type: "text", required: true },
            { key: "year_of_study", label: t("profile.yearOfStudy"), type: "text", required: true },
            { key: "student_id", label: t("profile.studentId"), type: "text", required: false },
            { key: "skills", label: t("profile.skills"), type: "text", required: false },
            { key: "interests", label: t("profile.interests"), type: "text", required: false },
          ].map((field) => (
            <div key={field.key} className={field.key === "student_id" ? "md:col-span-2" : ""}>
              <label htmlFor={`prof-${field.key}`} className="block text-sm font-medium text-slate-200 mb-1.5">
                {field.label} {field.required && <span className="text-cyan-400">*</span>}
              </label>
              <input
                id={`prof-${field.key}`}
                type={field.type}
                required={field.required}
                value={profile[field.key]}
                onChange={(e) => setProfile({ ...profile, [field.key]: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white focus:border-cyan-400 focus:outline-none"
              />
            </div>
          ))}

          <div className="md:col-span-2 pt-2">
            <button
              type="submit"
              disabled={savingProfile}
              className="inline-flex items-center gap-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-6 py-3.5 text-base font-semibold text-white hover:from-blue-500 hover:to-cyan-400 disabled:opacity-60 transition-all"
            >
              <Save className="h-5 w-5" aria-hidden="true" />
              <span>{savingProfile ? t("profile.savingBtn") : t("profile.saveProfileBtn")}</span>
            </button>
          </div>
        </form>

        {/* Optional Resume Upload (only enabled once initial profile exists in DB) */}
        {user?.profile_completed && (
          <div className="pt-6 border-t border-slate-800 space-y-3">
            <div className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-cyan-400" aria-hidden="true" />
              <h3 className="text-base font-semibold text-white">{t("profile.resumeTitle")}</h3>
            </div>
            <p className="text-xs text-slate-400">{t("profile.resumeDesc")}</p>

            {resumeMsg && (
              <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">
                {resumeMsg}
              </div>
            )}
            {resumeErr && (
              <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-200">
                {resumeErr}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#080e1d] p-4">
              <div className="text-sm">
                <div className="text-xs text-slate-400">{t("profile.resumeCurrent")}</div>
                <div className="mt-0.5 font-medium text-white">
                  {profile.resume_filename || t("profile.resumeNone")}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                <label className="cursor-pointer inline-flex items-center gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-4 py-2.5 text-sm font-semibold text-cyan-200 hover:bg-cyan-500/25">
                  <Upload className="h-4 w-4" aria-hidden="true" />
                  <span>{uploadingResume ? t("profile.resumeUploading") : t("profile.resumeUploadBtn")}</span>
                  <input
                    type="file"
                    accept=".pdf,.txt"
                    className="sr-only"
                    disabled={uploadingResume}
                    onChange={handleResumeUpload}
                  />
                </label>
                {profile.resume_filename && (
                  <button
                    type="button"
                    onClick={handleRemoveResume}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-sm font-semibold text-red-200 hover:bg-red-500/20"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                    <span>{t("profile.resumeRemoveBtn")}</span>
                  </button>
                )}
              </div>
            </div>
          </div>
        )}
      </section>

      {/* Language & Voice Preferences */}
      <section className="glass-panel rounded-2xl p-6 sm:p-8 space-y-5">
        <div className="flex items-center gap-2.5">
          <Globe className="h-5 w-5 text-cyan-400" aria-hidden="true" />
          <h2 className="text-xl font-semibold text-white">{t("profile.preferencesTitle")}</h2>
        </div>

        {prefMsg && (
          <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
            {prefMsg}
          </div>
        )}
        {prefErr && (
          <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-3.5 text-sm text-red-200">
            {prefErr}
          </div>
        )}

        <form onSubmit={handleSavePreferences} className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div>
            <label htmlFor="pref-ui-lang" className="block text-sm font-medium text-slate-200 mb-1.5">
              {t("profile.uiLanguageLabel")}
            </label>
            <select
              id="pref-ui-lang"
              value={prefs.ui_language}
              onChange={(e) => setPrefs({ ...prefs, ui_language: e.target.value })}
              className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white focus:border-cyan-400 focus:outline-none"
            >
              <option value="en">English</option>
              <option value="te">తెలుగు (Telugu)</option>
            </select>
          </div>

          <div>
            <label htmlFor="pref-voice-lang" className="block text-sm font-medium text-slate-200 mb-1.5">
              {t("profile.voiceLanguageLabel")}
            </label>
            <select
              id="pref-voice-lang"
              value={prefs.voice_language}
              onChange={(e) => setPrefs({ ...prefs, voice_language: e.target.value })}
              className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-3 text-base text-white focus:border-cyan-400 focus:outline-none"
            >
              <option value="en">English</option>
              <option value="te">తెలుగు (Telugu - te-IN)</option>
            </select>
          </div>

          <div className="md:col-span-2">
            <button
              type="submit"
              className="inline-flex items-center gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-5 py-3 text-sm font-semibold text-cyan-200 hover:bg-cyan-500/25"
            >
              <Save className="h-4 w-4" aria-hidden="true" />
              <span>{t("profile.savePreferencesBtn")}</span>
            </button>
          </div>
        </form>
      </section>

      {/* System-Level Push Notifications Settings */}
      <section className="glass-panel rounded-2xl p-6 sm:p-8 space-y-4">
        <div className="flex items-center gap-2.5">
          <BellRing className="h-5 w-5 text-cyan-400" aria-hidden="true" />
          <h2 className="text-xl font-semibold text-white">{t("notifications.systemPushTitle")}</h2>
        </div>
        <p className="text-sm text-slate-300 leading-relaxed">{t("notifications.systemPushDesc")}</p>

        {pushError && (
          <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-3.5 text-sm text-red-200">
            {pushError}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#080e1d] p-4">
          <div className="text-sm">
            {browserPermission === "unsupported" ? (
              <span className="text-slate-400">{t("notifications.browserUnsupported")}</span>
            ) : browserPermission === "denied" ? (
              <span className="text-amber-300">{t("notifications.browserDenied")}</span>
            ) : !pushStatus.configured ? (
              <span className="text-amber-300">{t("notifications.systemPushVapidMissing")}</span>
            ) : pushStatus.subscribed ? (
              <span className="text-emerald-300 font-semibold">
                {t("notifications.browserGranted", { count: pushStatus.active_devices_count || 1 })}
              </span>
            ) : (
              <span className="text-slate-300">{t("notifications.systemPushInactive")}</span>
            )}
          </div>

          {browserPermission !== "unsupported" &&
            browserPermission !== "denied" &&
            pushStatus.configured && (
              <div>
                {pushStatus.subscribed ? (
                  <button
                    type="button"
                    onClick={disableSystemNotifications}
                    disabled={pushBusy}
                    className="inline-flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/15 px-4 py-2.5 text-sm font-semibold text-red-200 hover:bg-red-500/25 disabled:opacity-50"
                  >
                    <BellOff className="h-4 w-4" aria-hidden="true" />
                    <span>{t("notifications.disableSystemBtn")}</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={enableSystemNotifications}
                    disabled={pushBusy}
                    className="inline-flex items-center gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-4 py-2.5 text-sm font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
                  >
                    <BellRing className="h-4 w-4" aria-hidden="true" />
                    <span>{t("notifications.enableBrowserBtn")}</span>
                  </button>
                )}
              </div>
            )}
        </div>
        <p className="text-xs text-slate-400">{t("notifications.browserNote")}</p>
      </section>

      {/* Password Change & Logout */}
      <section className="glass-panel rounded-2xl p-6 sm:p-8 space-y-5">
        <div className="flex items-center gap-2.5">
          <KeyRound className="h-5 w-5 text-purple-400" aria-hidden="true" />
          <h2 className="text-xl font-semibold text-white">{t("profile.securityTitle")}</h2>
        </div>

        {pwMsg && (
          <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
            {pwMsg}
          </div>
        )}
        {pwErr && (
          <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-3.5 text-sm text-red-200">
            {pwErr}
          </div>
        )}

        <form onSubmit={handleChangePassword} className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label htmlFor="pw-current" className="block text-sm font-medium text-slate-200 mb-1.5">
              {t("profile.currentPassword")}
            </label>
            <input
              id="pw-current"
              type="password"
              required
              value={pwForm.current_password}
              onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
              className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-2.5 text-white focus:border-cyan-400 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="pw-new" className="block text-sm font-medium text-slate-200 mb-1.5">
              {t("profile.newPassword")}
            </label>
            <input
              id="pw-new"
              type="password"
              required
              minLength={8}
              value={pwForm.new_password}
              onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
              className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-2.5 text-white focus:border-cyan-400 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="pw-confirm" className="block text-sm font-medium text-slate-200 mb-1.5">
              {t("profile.confirmNewPassword")}
            </label>
            <input
              id="pw-confirm"
              type="password"
              required
              value={pwForm.confirm_password}
              onChange={(e) => setPwForm({ ...pwForm, confirm_password: e.target.value })}
              className="w-full rounded-xl border border-slate-700 bg-[#080d1a] px-4 py-2.5 text-white focus:border-cyan-400 focus:outline-none"
            />
          </div>

          <div className="md:col-span-3 flex flex-wrap items-center justify-between gap-4 pt-2">
            <button
              type="submit"
              className="inline-flex items-center gap-2 rounded-xl border border-purple-400/40 bg-purple-500/15 px-5 py-2.5 text-sm font-semibold text-purple-200 hover:bg-purple-500/25"
            >
              <KeyRound className="h-4 w-4" aria-hidden="true" />
              <span>{t("profile.changePasswordBtn")}</span>
            </button>

            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/15 px-5 py-2.5 text-sm font-semibold text-red-200 hover:bg-red-500/25"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              <span>{t("profile.logoutBtn")}</span>
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
