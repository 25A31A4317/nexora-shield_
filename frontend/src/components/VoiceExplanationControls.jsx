import React, { useEffect, useState } from "react";
import { Pause, Play, RotateCcw, Square, Volume2 } from "lucide-react";
import { useLanguage } from "../context/LanguageContext";
import { voiceService } from "../services/voiceService";

export default function VoiceExplanationControls({ text, lang }) {
  const { t, uiLanguage } = useLanguage();
  const [speechState, setSpeechState] = useState("idle");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    return () => {
      voiceService.stop(false);
    };
  }, []);

  const handlePlay = async () => {
    setNotice("");
    const result = await voiceService.play(text, lang, setSpeechState);
    if (!result.started) {
      setNotice(uiLanguage === "te" ? result.reasonTe : result.reasonEn);
    }
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {speechState === "idle" && (
          <button
            type="button"
            onClick={handlePlay}
            className="inline-flex items-center gap-2 rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3.5 py-2 text-sm font-medium text-cyan-200 hover:bg-cyan-500/25 transition-colors"
          >
            <Volume2 className="h-4 w-4" aria-hidden="true" />
            <span>{t("voice.listen")}</span>
          </button>
        )}

        {speechState === "speaking" && (
          <button
            type="button"
            onClick={() => voiceService.pause()}
            className="inline-flex items-center gap-2 rounded-lg border border-amber-400/40 bg-amber-500/15 px-3.5 py-2 text-sm font-medium text-amber-200 hover:bg-amber-500/25"
          >
            <Pause className="h-4 w-4" aria-hidden="true" />
            <span>{t("voice.pause")}</span>
          </button>
        )}

        {speechState === "paused" && (
          <button
            type="button"
            onClick={() => voiceService.resume()}
            className="inline-flex items-center gap-2 rounded-lg border border-emerald-400/40 bg-emerald-500/15 px-3.5 py-2 text-sm font-medium text-emerald-200 hover:bg-emerald-500/25"
          >
            <Play className="h-4 w-4" aria-hidden="true" />
            <span>{t("voice.resume")}</span>
          </button>
        )}

        {speechState !== "idle" && (
          <>
            <button
              type="button"
              onClick={() => voiceService.replay()}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-600 bg-slate-800/80 px-3 py-2 text-sm font-medium text-slate-200 hover:bg-slate-700"
            >
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
              <span>{t("voice.replay")}</span>
            </button>
            <button
              type="button"
              onClick={() => voiceService.stop()}
              className="inline-flex items-center gap-2 rounded-lg border border-red-500/40 bg-red-500/15 px-3 py-2 text-sm font-medium text-red-200 hover:bg-red-500/25"
            >
              <Square className="h-4 w-4" aria-hidden="true" />
              <span>{t("voice.stop")}</span>
            </button>
          </>
        )}
      </div>

      {notice && (
        <div
          role="status"
          className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3.5 py-2.5 text-sm text-amber-200"
        >
          {notice}
        </div>
      )}
    </div>
  );
}
