import React, { createContext, useContext, useState } from "react";
import { translations } from "../i18n/translations";

const LanguageContext = createContext(null);

export function LanguageProvider({ children }) {
  const [uiLanguage, setUiLanguage] = useState(() => localStorage.getItem("nexora_ui_lang") || "en");
  const [voiceLanguage, setVoiceLanguage] = useState(() => localStorage.getItem("nexora_voice_lang") || "en");

  const applyLanguages = (uiLang, vLang) => {
    const safeUi = uiLang === "te" ? "te" : "en";
    const safeVoice = vLang === "te" ? "te" : "en";
    setUiLanguage(safeUi);
    setVoiceLanguage(safeVoice);
    localStorage.setItem("nexora_ui_lang", safeUi);
    localStorage.setItem("nexora_voice_lang", safeVoice);
  };

  const t = (path, vars = {}) => {
    const keys = path.split(".");
    let val = translations[uiLanguage] || translations.en;
    for (const k of keys) {
      val = val?.[k];
    }
    if (typeof val !== "string") {
      // Fallback to English if key missing
      let fallback = translations.en;
      for (const k of keys) fallback = fallback?.[k];
      val = typeof fallback === "string" ? fallback : path;
    }
    for (const [varKey, varVal] of Object.entries(vars)) {
      val = val.replaceAll(`{${varKey}}`, varVal ?? "");
    }
    return val;
  };

  return (
    <LanguageContext.Provider
      value={{ uiLanguage, voiceLanguage, setUiLanguage, setVoiceLanguage, applyLanguages, t }}
    >
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  return useContext(LanguageContext);
}
