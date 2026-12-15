import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import api from "../services/api";
import { useLanguage } from "./LanguageContext";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const { applyLanguages } = useLanguage();

  const clearSession = useCallback(() => {
    localStorage.removeItem("nexora_token");
    sessionStorage.removeItem("nexora_token");
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const token = localStorage.getItem("nexora_token");
    if (!token) {
      setUser(null);
      setLoading(false);
      return null;
    }
    try {
      const res = await api.get("/api/auth/me");
      setUser(res.data);
      applyLanguages(res.data.ui_language, res.data.voice_language);
      setLoading(false);
      return res.data;
    } catch {
      clearSession();
      setLoading(false);
      return null;
    }
  }, [applyLanguages, clearSession]);

  useEffect(() => {
    refreshUser();
    const handleUnauthorized = () => clearSession();
    window.addEventListener("nexora:unauthorized", handleUnauthorized);
    return () => window.removeEventListener("nexora:unauthorized", handleUnauthorized);
  }, [clearSession, refreshUser]);

  const login = async (email, password) => {
    const res = await api.post("/api/auth/login", { email, password });
    localStorage.setItem("nexora_token", res.data.access_token);
    setUser(res.data.user);
    applyLanguages(res.data.user.ui_language, res.data.user.voice_language);
    return res.data.user;
  };

  const register = async (payload) => {
    const res = await api.post("/api/auth/register", payload);
    return res.data;
  };

  const logout = async () => {
    try {
      await api.post("/api/auth/logout");
    } catch {
      // Ignore network errors during logout
    } finally {
      clearSession();
    }
  };

  return (
    <AuthContext.Provider value={{ user, setUser, loading, login, register, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
