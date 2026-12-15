import React from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { LanguageProvider } from "./context/LanguageContext";
import { NotificationProvider } from "./context/NotificationContext";
import Layout from "./components/Layout";
import RegisterPage from "./pages/RegisterPage";
import LoginPage from "./pages/LoginPage";
import ForgotPasswordPage from "./pages/ForgotPasswordPage";
import ResetPasswordPage from "./pages/ResetPasswordPage";
import GuardianAcceptPage from "./pages/GuardianAcceptPage";
import DashboardPage from "./pages/DashboardPage";
import StudentProfilePage from "./pages/StudentProfilePage";
import EmailOffersPage from "./pages/EmailOffersPage";
import NexoraAssistantPage from "./pages/NexoraAssistantPage";
import AlertsSafetyPage from "./pages/AlertsSafetyPage";
import AlertDetailPage from "./pages/AlertDetailPage";
import AdminPage from "./pages/AdminPage";
import PrivacyPolicyPage from "./pages/PrivacyPolicyPage";
import TermsPage from "./pages/TermsPage";

function ProtectedStudentRoute({ children, allowIncompleteProfile = false }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-300">
        Loading NEXORA...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (user.role === "admin") {
    return <Navigate to="/admin" replace />;
  }
  if (!allowIncompleteProfile && !user.profile_completed) {
    return <Navigate to="/profile" replace />;
  }
  return <Layout>{children}</Layout>;
}

function ProtectedAdminRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-300">
        Loading NEXORA...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== "admin") return <Navigate to="/dashboard" replace />;
  return children;
}

function GuestOnlyRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-300">
        Loading NEXORA...
      </div>
    );
  }
  if (user) {
    if (user.role === "admin") return <Navigate to="/admin" replace />;
    return <Navigate to={user.profile_completed ? "/dashboard" : "/profile"} replace />;
  }
  return children;
}

function RootRedirect() {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role === "admin") return <Navigate to="/admin" replace />;
  return <Navigate to={user.profile_completed ? "/dashboard" : "/profile"} replace />;
}

function LegacyConnectRedirect() {
  const location = useLocation();
  return <Navigate to={`/offers${location.search || "?tab=scanner"}`} replace />;
}

export default function App() {
  return (
    <LanguageProvider>
      <AuthProvider>
        <NotificationProvider>
          <Routes>
          <Route path="/" element={<RootRedirect />} />

          <Route
            path="/login"
            element={
              <GuestOnlyRoute>
                <LoginPage />
              </GuestOnlyRoute>
            }
          />
          <Route
            path="/register"
            element={
              <GuestOnlyRoute>
                <RegisterPage />
              </GuestOnlyRoute>
            }
          />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/guardian/accept" element={<GuardianAcceptPage />} />
          <Route path="/privacy" element={<PrivacyPolicyPage />} />
          <Route path="/terms" element={<TermsPage />} />

          <Route
            path="/dashboard"
            element={
              <ProtectedStudentRoute>
                <DashboardPage />
              </ProtectedStudentRoute>
            }
          />
          <Route
            path="/profile"
            element={
              <ProtectedStudentRoute allowIncompleteProfile>
                <StudentProfilePage />
              </ProtectedStudentRoute>
            }
          />
          <Route
            path="/offers"
            element={
              <ProtectedStudentRoute>
                <EmailOffersPage />
              </ProtectedStudentRoute>
            }
          />
          <Route
            path="/assistant"
            element={
              <ProtectedStudentRoute>
                <NexoraAssistantPage />
              </ProtectedStudentRoute>
            }
          />
          <Route path="/connect-protect" element={<LegacyConnectRedirect />} />
          <Route
            path="/alerts-safety"
            element={
              <ProtectedStudentRoute>
                <AlertsSafetyPage />
              </ProtectedStudentRoute>
            }
          />
          <Route
            path="/alerts/:alertId"
            element={
              <ProtectedStudentRoute>
                <AlertDetailPage />
              </ProtectedStudentRoute>
            }
          />

          <Route
            path="/admin"
            element={
              <ProtectedAdminRoute>
                <AdminPage />
              </ProtectedAdminRoute>
            }
          />

          <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </NotificationProvider>
      </AuthProvider>
    </LanguageProvider>
  );
}
