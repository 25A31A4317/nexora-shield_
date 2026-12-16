import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Bot,
  History,
  MessageSquarePlus,
  Mic,
  MicOff,
  Send,
  Sparkles,
  Trash2,
  User,
} from "lucide-react";
import api from "../services/api";
import { useLanguage } from "../context/LanguageContext";
import VoiceExplanationControls from "../components/VoiceExplanationControls";

export default function NexoraAssistantPage() {
  const { t, uiLanguage, voiceLanguage } = useLanguage();

  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [llmConfigured, setLlmConfigured] = useState(false);
  const [showMobileHistory, setShowMobileHistory] = useState(false);

  const [listening, setListening] = useState(false);
  const [micNotice, setMicNotice] = useState("");
  const recognitionRef = useRef(null);
  const bottomRef = useRef(null);

  const loadConversations = useCallback(async () => {
    try {
      const [convRes, healthRes] = await Promise.all([
        api.get("/api/assistant/conversations"),
        api.get("/api/health").catch(() => ({ data: { ai_llm_configured: false } })),
      ]);
      setConversations(convRes.data || []);
      setLlmConfigured(Boolean(healthRes.data?.ai_llm_configured));
    } catch (err) {
      setError(err.response?.data?.detail || t("assistant.errLoadHistory"));
    } finally {
      setLoadingHistory(false);
    }
  }, [t]);

  useEffect(() => {
    loadConversations();
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // ignore cleanup
        }
      }
    };
  }, [loadConversations]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const openConversation = async (convId) => {
    setError("");
    setActiveConvId(convId);
    setShowMobileHistory(false);
    try {
      const res = await api.get(`/api/assistant/conversations/${convId}`);
      setMessages(res.data.messages || []);
    } catch (err) {
      setError(err.response?.data?.detail || t("assistant.errLoadHistory"));
    }
  };

  const handleNewConversation = () => {
    setActiveConvId(null);
    setMessages([]);
    setError("");
    setShowMobileHistory(false);
  };

  const handleDeleteConversation = async (e, convId) => {
    e.stopPropagation();
    setError("");
    try {
      await api.delete(`/api/assistant/conversations/${convId}`);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConvId === convId) {
        setActiveConvId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err.response?.data?.detail || t("assistant.errLoadHistory"));
    }
  };

  const handleClearConversations = async () => {
    setError("");
    try {
      await api.delete("/api/assistant/conversations");
      setConversations([]);
      setActiveConvId(null);
      setMessages([]);
    } catch (err) {
      setError(err.response?.data?.detail || t("assistant.errLoadHistory"));
    }
  };

  const sendMessage = async (textOverride = null) => {
    const text = (textOverride !== null ? textOverride : input).trim();
    if (!text || sending) return;

    setError("");
    setSending(true);
    if (textOverride === null) {
      setInput("");
    }

    const optimisticUser = {
      id: `temp-${Date.now()}`,
      role: "user",
      content: text,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const res = await api.post("/api/assistant/chat", {
        conversation_id: activeConvId,
        message: text,
        language: uiLanguage === "te" ? "te" : "en",
      });
      setActiveConvId(res.data.conversation_id);
      setLlmConfigured(Boolean(res.data.llm_configured));
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUser.id),
        res.data.user_message,
        res.data.assistant_message,
      ]);
      await loadConversations();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== optimisticUser.id));
      if (textOverride === null) setInput(text);
      setError(err.response?.data?.detail || t("assistant.errSend"));
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const toggleVoiceInput = () => {
    setMicNotice("");
    const SpeechRecognition =
      typeof window !== "undefined" &&
      (window.SpeechRecognition || window.webkitSpeechRecognition);

    if (!SpeechRecognition) {
      setMicNotice(t("assistant.micUnsupported"));
      return;
    }

    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    try {
      const recognition = new SpeechRecognition();
      recognition.lang = voiceLanguage === "te" || uiLanguage === "te" ? "te-IN" : "en-IN";
      recognition.interimResults = true;
      recognition.continuous = false;

      const basePrefix = input.trim() ? `${input.trim()} ` : "";
      recognition.onstart = () => setListening(true);
      recognition.onresult = (event) => {
        let transcript = "";
        for (let i = 0; i < event.results.length; i += 1) {
          transcript += event.results[i][0].transcript;
        }
        setInput(`${basePrefix}${transcript}`.trimStart());
      };
      recognition.onerror = (event) => {
        setListening(false);
        setMicNotice(t("assistant.micError", { error: event.error || "mic_error" }));
      };
      recognition.onend = () => {
        setListening(false);
      };

      recognitionRef.current = recognition;
      recognition.start();
    } catch (err) {
      setListening(false);
      setMicNotice(t("assistant.micError", { error: err?.message || "start_failed" }));
    }
  };

  const suggestedPrompts = t("assistant.prompts") || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex items-center gap-3">
            <Bot className="h-7 w-7 text-cyan-400" aria-hidden="true" />
            <h1 className="text-3xl font-bold text-white">{t("assistant.title")}</h1>
          </div>
          <p className="text-sm sm:text-base text-slate-400">{t("assistant.subtitle")}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`rounded-full border px-3 py-1 text-xs font-semibold ${
              llmConfigured
                ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                : "border-cyan-500/40 bg-cyan-500/15 text-cyan-200"
            }`}
          >
            {llmConfigured ? t("assistant.llmActiveBadge") : t("assistant.groundedBadge")}
          </span>
          <button
            type="button"
            onClick={() => setShowMobileHistory(!showMobileHistory)}
            className="lg:hidden inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200"
          >
            <History className="h-4 w-4 text-cyan-400" aria-hidden="true" />
            <span>{t("assistant.historyTitle")}</span>
          </button>
        </div>
      </header>

      {!llmConfigured && (
        <div className="rounded-xl border border-cyan-500/25 bg-cyan-950/20 px-4 py-3 text-xs text-cyan-100">
          {t("assistant.llmNotConfiguredNote")}
        </div>
      )}

      {error && (
        <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
          {error}
        </div>
      )}

      {/* Main ChatGPT-Style Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 min-h-[580px]">
        {/* Left Chat History Sidebar */}
        <aside
          className={`${
            showMobileHistory ? "block" : "hidden"
          } lg:block lg:col-span-4 xl:col-span-3 glass-panel rounded-2xl p-4 flex flex-col justify-between space-y-4 max-h-[650px]`}
        >
          <div className="space-y-3 overflow-hidden flex flex-col flex-1">
            <button
              type="button"
              onClick={handleNewConversation}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2.5 text-sm font-semibold text-white hover:from-blue-500 hover:to-cyan-400"
            >
              <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
              <span>{t("assistant.newChatBtn")}</span>
            </button>

            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 pt-1">
              {t("assistant.historyTitle")}
            </div>

            <div className="flex-1 overflow-y-auto space-y-1.5 pr-1">
              {loadingHistory ? (
                <p className="text-xs text-slate-400 py-2">Loading...</p>
              ) : conversations.length === 0 ? (
                <p className="text-xs text-slate-400 py-2">{t("assistant.noHistory")}</p>
              ) : (
                conversations.map((conv) => (
                  <div
                    key={conv.id}
                    onClick={() => openConversation(conv.id)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") openConversation(conv.id);
                    }}
                    className={`group flex items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-xs cursor-pointer border transition-colors ${
                      activeConvId === conv.id
                        ? "border-cyan-400/50 bg-cyan-500/15 text-cyan-100"
                        : "border-transparent bg-slate-900/50 text-slate-300 hover:bg-slate-800/80 hover:text-white"
                    }`}
                  >
                    <span className="truncate font-medium">{conv.title}</span>
                    <button
                      type="button"
                      onClick={(e) => handleDeleteConversation(e, conv.id)}
                      aria-label={`Delete ${conv.title}`}
                      className="text-slate-500 hover:text-red-300 p-1 shrink-0"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>

          {conversations.length > 0 && (
            <button
              type="button"
              onClick={handleClearConversations}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-red-500/35 bg-red-500/10 px-3 py-2 text-xs font-semibold text-red-200 hover:bg-red-500/20"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t("assistant.clearChatsBtn")}</span>
            </button>
          )}
        </aside>

        {/* Right Conversation Thread + Composer */}
        <section className="lg:col-span-8 xl:col-span-9 glass-panel rounded-2xl flex flex-col h-[650px] overflow-hidden">
          <div className="flex-1 overflow-y-auto p-5 sm:p-6 space-y-5">
            {messages.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center space-y-6 py-8">
                <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-500/25 to-blue-600/25 border border-cyan-400/40 shadow-glow">
                  <Sparkles className="h-8 w-8 text-cyan-300" aria-hidden="true" />
                </div>
                <div className="max-w-lg space-y-2">
                  <h2 className="text-xl sm:text-2xl font-bold text-white">{t("assistant.welcomeTitle")}</h2>
                  <p className="text-sm text-slate-300 leading-relaxed">{t("assistant.welcomeSubtitle")}</p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full max-w-2xl pt-2">
                  {Array.isArray(suggestedPrompts) &&
                    suggestedPrompts.map((promptText, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => sendMessage(promptText)}
                        className="text-left rounded-xl border border-cyan-500/25 bg-[#080e1d] p-3.5 text-xs sm:text-sm text-slate-200 hover:border-cyan-400/60 hover:bg-slate-800/80 transition-colors"
                      >
                        {promptText}
                      </button>
                    ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => {
                const isUser = msg.role === "user";
                return (
                  <div
                    key={msg.id}
                    className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
                  >
                    {!isUser && (
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-cyan-500/20 border border-cyan-400/40">
                        <Bot className="h-5 w-5 text-cyan-300" aria-hidden="true" />
                      </div>
                    )}

                    <div
                      className={`max-w-[85%] rounded-2xl px-4 py-3.5 space-y-3 ${
                        isUser
                          ? "bg-gradient-to-r from-blue-600/35 to-cyan-600/30 border border-cyan-400/35 text-white"
                          : "bg-[#080e1d] border border-slate-700/80 text-slate-100"
                      }`}
                    >
                      <div className="text-xs font-semibold text-cyan-300">
                        {isUser ? t("assistant.youLabel") : t("assistant.aiLabel")}
                      </div>
                      <div className="text-sm leading-relaxed whitespace-pre-wrap break-words">
                        {msg.content}
                      </div>

                      {!isUser && (
                        <div className="pt-1 border-t border-slate-800/80">
                          <VoiceExplanationControls
                            text={msg.content}
                            lang={msg.metadata?.tts_lang || msg.metadata?.language || voiceLanguage || uiLanguage}
                          />
                        </div>
                      )}
                    </div>

                    {isUser && (
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-purple-500/20 border border-purple-400/40">
                        <User className="h-5 w-5 text-purple-200" aria-hidden="true" />
                      </div>
                    )}
                  </div>
                );
              })
            )}

            {sending && (
              <div className="flex items-center gap-3 text-sm text-cyan-200">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-cyan-500/20 border border-cyan-400/40">
                  <Bot className="h-5 w-5 text-cyan-300 animate-pulse" aria-hidden="true" />
                </div>
                <span>{t("assistant.sendingBtn")}</span>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Composer */}
          <div className="border-t border-cyan-500/20 bg-[#070c19] p-4 space-y-2.5">
            {listening && (
              <div role="status" className="text-xs font-medium text-emerald-300 flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-emerald-400 animate-ping" />
                <span>{t("assistant.micListening")}</span>
              </div>
            )}

            {micNotice && (
              <div role="status" className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                {micNotice}
              </div>
            )}

            <div className="flex items-end gap-2.5">
              <button
                type="button"
                onClick={toggleVoiceInput}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-3 text-xs sm:text-sm font-semibold transition-colors shrink-0 ${
                  listening
                    ? "border-red-500/60 bg-red-500/20 text-red-200 hover:bg-red-500/30"
                    : "border-cyan-500/40 bg-cyan-500/10 text-cyan-200 hover:bg-cyan-500/20"
                }`}
                aria-label={listening ? t("assistant.micStop") : t("assistant.micStart")}
              >
                {listening ? <MicOff className="h-4 w-4" aria-hidden="true" /> : <Mic className="h-4 w-4" aria-hidden="true" />}
                <span className="hidden sm:inline">
                  {listening ? t("assistant.micStop") : t("assistant.micStart")}
                </span>
              </button>

              <textarea
                rows={2}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={t("assistant.inputPlaceholder")}
                className="flex-1 resize-none rounded-xl border border-slate-700 bg-[#0b1224] px-4 py-2.5 text-sm text-white placeholder-slate-400 focus:border-cyan-400 focus:outline-none"
              />

              <button
                type="button"
                onClick={() => sendMessage()}
                disabled={sending || !input.trim()}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-3 text-sm font-semibold text-white hover:from-blue-500 hover:to-cyan-400 disabled:opacity-50 shrink-0"
              >
                <Send className="h-4 w-4" aria-hidden="true" />
                <span className="hidden sm:inline">{t("assistant.sendBtn")}</span>
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
