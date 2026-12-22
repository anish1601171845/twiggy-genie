"use client";
import { Mic, MicOff } from "lucide-react";
import { useRef, useState } from "react";

type Rec = {
  lang: string;
  interimResults: boolean;
  onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
  start: () => void;
  stop: () => void;
};

export const VOICE_LANGS = [
  { code: "en-IN", label: "English" },
  { code: "hi-IN", label: "हिन्दी / Hinglish" },
  { code: "te-IN", label: "తెలుగు" },
];

/** Browser speech recognition. The transcript goes into the editable input; it is never auto-sent,
 * and recognition errors can never place an order (approval is a separate explicit step). */
export function VoiceButton({ lang, onTranscript }: { lang: string; onTranscript: (t: string) => void }) {
  const [listening, setListening] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const rec = useRef<Rec | null>(null);
  const W = typeof window !== "undefined" ? (window as unknown as Record<string, new () => Rec>) : null;
  const Ctor = W?.SpeechRecognition ?? W?.webkitSpeechRecognition;

  function toggle() {
    if (!Ctor) {
      setErr("Voice input isn't supported in this browser — please type instead.");
      return;
    }
    if (listening) {
      rec.current?.stop();
      return;
    }
    const r = new Ctor();
    r.lang = lang;
    r.interimResults = true;
    r.onresult = (e) => onTranscript(Array.from(e.results).map((x) => x[0].transcript).join(" "));
    r.onerror = (e) => setErr(e.error === "not-allowed" ? "Microphone permission denied — you can type instead." : `Voice error: ${e.error}`);
    r.onend = () => setListening(false);
    rec.current = r;
    setErr(null);
    setListening(true);
    r.start();
  }

  return (
    <div className="relative">
      <button
        type="button"
        onClick={toggle}
        aria-pressed={listening}
        aria-label={listening ? "Stop voice input" : "Start voice input"}
        className={`flex h-10 w-10 items-center justify-center rounded-full ${listening ? "animate-pulse bg-chili text-white" : "bg-cream-2 text-ink hover:bg-brand-100"}`}
      >
        {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
      </button>
      {err && <p role="alert" className="absolute bottom-12 left-0 w-60 rounded-lg bg-charcoal p-2 text-xs text-cream">{err}</p>}
    </div>
  );
}

export function speak(text: string, lang: string) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text.replace(/[*_`#>]/g, "").slice(0, 600));
  u.lang = lang;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
}
