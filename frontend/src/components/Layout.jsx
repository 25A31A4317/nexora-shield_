import React, { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Bot,
  Briefcase,
  LayoutDashboard,
  LogOut,
  Menu,
  ShieldCheck,
  UserCheck,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import NotificationBellCenter from "./NotificationBellCenter";

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems = [
    { to: "/dashboard", label: t("nav.dashboard"), icon: LayoutDashboard },
    { to: "/profile", label: t("nav.profile"), icon: UserCheck },
    { to: "/offers", label: t("nav.emailOffers"), icon: Briefcase },
    { to: "/assistant", label: t("nav.aiAssistant"), icon: Bot },
  ];

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const renderNavLinks = (onClickItem) => (
    <nav className="flex-1 space-y-2 px-4 py-4" aria-label="Main navigation">
      {navItems.map((item) => {
        const Icon = item.icon;
        const locked = user && !user.profile_completed && item.to !== "/profile";
        return (
          <NavLink
            key={item.to}
            to={locked ? "/profile" : item.to}
            onClick={(e) => {
              if (locked) {
                e.preventDefault();
                navigate("/profile");
              }
              if (onClickItem) onClickItem();
            }}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl px-4 py-3.5 text-base font-medium transition-all ${
                isActive && !locked
                  ? "bg-gradient-to-r from-blue-600/30 to-cyan-500/20 text-cyan-200 border border-cyan-400/40 shadow-glow"
                  : locked
                  ? "text-slate-500 cursor-not-allowed opacity-60"
                  : "text-slate-300 hover:bg-slate-800/70 hover:text-white border border-transparent"
              }`
            }
          >
            <Icon className="h-5 w-5 shrink-0 text-cyan-400" aria-hidden="true" />
            <span>{item.label}</span>
          </NavLink>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-[#050811] text-slate-100">
      {/* Mobile Header */}
      <header className="lg:hidden flex items-center justify-between gap-2 px-4 py-3 border-b border-cyan-500/20 bg-[#0a1122]/90 backdrop-blur-md sticky top-0 z-30">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-7 w-7 text-cyan-400" aria-hidden="true" />
          <span className="text-lg font-bold tracking-wider text-white">{t("brandName")}</span>
        </div>
        <div className="flex items-center gap-2">
          {user?.profile_completed && <NotificationBellCenter />}
          <button
            type="button"
            onClick={() => setMobileOpen(!mobileOpen)}
            className="inline-flex items-center gap-2 rounded-lg border border-cyan-500/30 bg-slate-900/80 px-3 py-2 text-sm font-medium text-slate-200"
            aria-expanded={mobileOpen}
            aria-label="Toggle navigation menu"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            <span>Menu</span>
          </button>
        </div>
      </header>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-40 flex">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-50 w-72 max-w-[85vw] flex flex-col bg-[#0a1122] border-r border-cyan-500/20 h-full">
            <div className="flex items-center justify-between px-5 py-5 border-b border-cyan-500/15">
              <div className="flex items-center gap-3">
                <ShieldCheck className="h-8 w-8 text-cyan-400" aria-hidden="true" />
                <div>
                  <div className="text-xl font-bold tracking-wider text-white">{t("brandName")}</div>
                  <div className="text-xs text-cyan-300/80">{t("brandTagline")}</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="p-2 text-slate-400 hover:text-white"
                aria-label="Close menu"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderNavLinks(() => setMobileOpen(false))}
            <div className="p-4 border-t border-cyan-500/15">
              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center justify-center gap-2.5 rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-base font-medium text-red-200 hover:bg-red-500/20"
              >
                <LogOut className="h-5 w-5" aria-hidden="true" />
                <span>{t("nav.logout")}</span>
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Desktop Left Sidebar */}
      <aside className="hidden lg:flex lg:w-72 lg:shrink-0 lg:flex-col border-r border-cyan-500/20 bg-[#080e1d]/95 sticky top-0 h-screen">
        <div className="px-6 py-6 border-b border-cyan-500/15">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-500/25 to-blue-600/25 border border-cyan-400/40 shadow-glow">
              <ShieldCheck className="h-6 w-6 text-cyan-300" aria-hidden="true" />
            </div>
            <div>
              <div className="text-xl font-bold tracking-wider text-white">{t("brandName")}</div>
              <div className="text-xs text-slate-400 leading-snug">{t("brandTagline")}</div>
            </div>
          </div>
        </div>

        {renderNavLinks(null)}

        <div className="p-4 border-t border-cyan-500/15">
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center gap-3 rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-base font-medium text-red-200 hover:bg-red-500/20 transition-colors"
          >
            <LogOut className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("nav.logout")}</span>
          </button>
        </div>
      </aside>

      {/* Main Content Area occupying the majority of screen */}
      <div className="flex-1 min-w-0 flex flex-col">
        {user?.profile_completed && (
          <div className="hidden lg:flex items-center justify-end px-12 pt-5 pb-1">
            <NotificationBellCenter />
          </div>
        )}
        <main className="flex-1 min-w-0 px-4 py-6 sm:px-8 lg:px-10 lg:py-8">
          <div className="mx-auto max-w-6xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
