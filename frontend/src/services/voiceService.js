// Modular Browser Text-to-Speech Service (adaptable for future external TTS providers)

class VoiceService {
  constructor() {
    this.lastText = "";
    this.lastLang = "en";
    this.onStateChange = null;
    this.state = "idle"; // idle | speaking | paused
  }

  isSupported() {
    return typeof window !== "undefined" && "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
  }

  getVoices() {
    if (!this.isSupported()) return [];
    return window.speechSynthesis.getVoices() || [];
  }

  waitForVoices(timeoutMs = 1200) {
    return new Promise((resolve) => {
      if (!this.isSupported()) {
        resolve([]);
        return;
      }
      const existing = this.getVoices();
      if (existing.length > 0) {
        resolve(existing);
        return;
      }
      let settled = false;
      const done = () => {
        if (!settled) {
          settled = true;
          resolve(this.getVoices());
        }
      };
      window.speechSynthesis.addEventListener("voiceschanged", done, { once: true });
      setTimeout(done, timeoutMs);
    });
  }

  findVoiceForLanguage(lang, voicesList = null) {
    const voices = voicesList || this.getVoices();
    if (lang === "te") {
      // Strictly require a real Telugu (te-IN or te) voice. Never pretend English is Telugu.
      return (
        voices.find((v) => v.lang.toLowerCase() === "te-in") ||
        voices.find((v) => v.lang.toLowerCase().startsWith("te")) ||
        null
      );
    }
    return (
      voices.find((v) => v.lang.toLowerCase() === "en-in") ||
      voices.find((v) => v.lang.toLowerCase() === "en-us") ||
      voices.find((v) => v.lang.toLowerCase().startsWith("en")) ||
      null
    );
  }

  async checkVoiceAvailability(lang) {
    if (!this.isSupported()) {
      return {
        supported: false,
        available: false,
        voiceName: null,
        reasonEn: "Browser Text-to-Speech is not supported in this browser.",
        reasonTe: "ఈ బ్రౌజర్‌లో వాయిస్ రీడింగ్ (Text-to-Speech) సౌకర్యం లేదు.",
      };
    }

    const voices = await this.waitForVoices();
    const matched = this.findVoiceForLanguage(lang, voices);

    if (!matched && lang === "te") {
      return {
        supported: true,
        available: false,
        voiceName: null,
        reasonEn:
          "No Telugu (te-IN) speech voice is installed on this device/browser. NEXORA will not use an English voice to read Telugu text. Install a Telugu TTS voice in your OS or Chrome/Edge settings, or switch the explanation language to English.",
        reasonTe:
          "ఈ పరికరం లేదా బ్రౌజర్‌లో తెలుగు (te-IN) వాయిస్ అందుబాటులో లేదు. తెలుగు పాఠ్యాన్ని ఇంగ్లీష్ వాయిస్‌తో చదవడం జరగదు. దయచేసి మీ పరికరంలో తెలుగు వాయిస్‌ను ఇన్‌స్టాల్ చేయండి లేదా వివరణ భాషను English కు మార్చండి.",
      };
    }

    if (!matched) {
      return {
        supported: true,
        available: false,
        voiceName: null,
        reasonEn: "No English speech voice is currently available on this device.",
        reasonTe: "ఈ పరికరంలో ఇంగ్లీష్ వాయిస్ అందుబాటులో లేదు.",
      };
    }

    return {
      supported: true,
      available: true,
      voiceName: matched.name,
      voiceLang: matched.lang,
      reasonEn: "",
      reasonTe: "",
    };
  }

  _setState(nextState) {
    this.state = nextState;
    if (typeof this.onStateChange === "function") {
      this.onStateChange(nextState);
    }
  }

  async play(text, lang, onStateChange = null) {
    if (onStateChange) this.onStateChange = onStateChange;
    const availability = await this.checkVoiceAvailability(lang);
    if (!availability.available) {
      this._setState("idle");
      return { started: false, ...availability };
    }

    this.stop(false);

    const voices = this.getVoices();
    const voice = this.findVoiceForLanguage(lang, voices);
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.voice = voice;
    utterance.lang = lang === "te" ? voice.lang || "te-IN" : voice.lang || "en-US";
    utterance.rate = 0.96;

    this.lastText = text;
    this.lastLang = lang;

    utterance.onstart = () => this._setState("speaking");
    utterance.onpause = () => this._setState("paused");
    utterance.onresume = () => this._setState("speaking");
    utterance.onend = () => this._setState("idle");
    utterance.onerror = () => this._setState("idle");

    window.speechSynthesis.speak(utterance);
    this._setState("speaking");
    return { started: true, ...availability };
  }

  pause() {
    if (!this.isSupported()) return;
    if (window.speechSynthesis.speaking && !window.speechSynthesis.paused) {
      window.speechSynthesis.pause();
      this._setState("paused");
    }
  }

  resume() {
    if (!this.isSupported()) return;
    if (window.speechSynthesis.paused) {
      window.speechSynthesis.resume();
      this._setState("speaking");
    }
  }

  async replay() {
    if (!this.lastText) return { started: false };
    return this.play(this.lastText, this.lastLang, this.onStateChange);
  }

  stop(notify = true) {
    if (!this.isSupported()) return;
    window.speechSynthesis.cancel();
    if (notify) this._setState("idle");
  }
}

export const voiceService = new VoiceService();
