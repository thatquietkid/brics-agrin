"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import { Sparkles, Globe, ChevronDown, ChevronUp, BookOpen, AlertTriangle, WifiOff } from "lucide-react";
import { getAdvisory, AdvisoryResponse, ServiceUnavailableError, ValidationError } from "@/lib/api";

const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिंदी" },
  { code: "pt", label: "Português" },
  { code: "zh", label: "中文" },
  { code: "es", label: "Español" },
];

interface Props {
  lat: number;
  long: number;
  diagnosticId: string | null;
  crop: string | null;
}

function SkeletonAdvisory() {
  return (
    <div className="space-y-3 animate-pulse">
      {[...Array(5)].map((_, i) => (
        <div
          key={i}
          className="h-3 rounded-full bg-white/15"
          style={{ width: `${85 - i * 8}%` }}
        />
      ))}
      <div className="h-3 rounded-full bg-white/10 w-4/5" />
      <div className="h-3 rounded-full bg-white/10 w-3/5" />
    </div>
  );
}

export default function AdvisoryPanel({ lat, long, diagnosticId, crop }: Props) {
  const [language, setLanguage] = useState("en");
  const [result, setResult] = useState<AdvisoryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ type: "service" | "validation" | "unknown"; message: string } | null>(null);
  const [sourcesOpen, setSourcesOpen] = useState(false);

  const generate = async () => {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await getAdvisory({
        lat,
        long,
        diagnostic_id: diagnosticId || null,
        crop: crop || null,
        language,
      });
      setResult(res);
      setSourcesOpen(false);
    } catch (e: unknown) {
      if (e instanceof ServiceUnavailableError) {
        setError({ type: "service", message: "Advisory service is temporarily unavailable. Groq LLM or Qdrant vector store may be down. Please try again in a moment." });
      } else if (e instanceof ValidationError) {
        setError({ type: "validation", message: "Invalid advisory request. Check that latitude/longitude values are valid." });
      } else {
        setError({ type: "unknown", message: e instanceof Error ? e.message : "An unexpected error occurred." });
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Language selector */}
      <div>
        <label className="text-white/60 text-xs uppercase tracking-widest font-semibold mb-2 block">
          <Globe size={11} className="inline mr-1" />
          Language
        </label>
        <div className="flex flex-wrap gap-2">
          {LANGUAGES.map((lang) => (
            <button
              key={lang.code}
              onClick={() => { setLanguage(lang.code); setResult(null); }}
              className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-all duration-200 border ${
                language === lang.code
                  ? "bg-emerald-500/30 border-emerald-400/60 text-emerald-200"
                  : "bg-white/5 border-white/15 text-white/60 hover:bg-white/10 hover:text-white"
              }`}
            >
              {lang.label}
            </button>
          ))}
        </div>
      </div>

      {/* Generate button */}
      <button
        onClick={generate}
        disabled={loading}
        className="w-full py-3 rounded-xl font-semibold text-sm transition-all duration-200
          bg-gradient-to-r from-violet-600 to-indigo-600
          hover:from-violet-500 hover:to-indigo-500
          disabled:opacity-50 disabled:cursor-not-allowed text-white
          flex items-center justify-center gap-2"
      >
        {loading ? (
          <>
            <div className="w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
            Generating advisory…
          </>
        ) : (
          <>
            <Sparkles size={16} />
            Generate 7-Day Action Plan
          </>
        )}
      </button>

      {loading && (
        <p className="text-center text-white/30 text-xs">
          Querying FAO knowledge base & generating via Groq LLM…
        </p>
      )}

      {/* Error states — distinct per error type */}
      {error && (
        <div className={`p-4 rounded-xl border text-sm ${
          error.type === "service"
            ? "bg-orange-500/15 border-orange-500/30 text-orange-200"
            : "bg-red-500/15 border-red-500/30 text-red-200"
        }`}>
          <div className="flex items-start gap-2">
            {error.type === "service" ? (
              <WifiOff size={16} className="mt-0.5 flex-shrink-0" />
            ) : (
              <AlertTriangle size={16} className="mt-0.5 flex-shrink-0" />
            )}
            <div>
              <p className="font-semibold mb-1">
                {error.type === "service" ? "Service Unavailable" : "Request Error"}
              </p>
              <p className="text-xs opacity-80">{error.message}</p>
            </div>
          </div>
        </div>
      )}

      {/* Advisory result */}
      {result && (
        <div className="rounded-2xl bg-white/5 border border-white/10 overflow-hidden">
          {/* Header */}
          <div className="px-4 py-3 bg-gradient-to-r from-violet-600/30 to-indigo-600/20 border-b border-white/10 flex items-center justify-between">
            <div>
              <p className="text-white font-semibold text-sm">{result.crop} — Advisory</p>
              <p className="text-white/40 text-xs">{LANGUAGES.find(l => l.code === result.language)?.label} · {result.advisory_id.slice(0, 8)}…</p>
            </div>
            <Sparkles size={16} className="text-violet-300" />
          </div>

          {/* Markdown content */}
          <div className="p-4 prose prose-invert prose-sm max-w-none
            prose-headings:text-white prose-headings:font-bold prose-headings:text-sm
            prose-p:text-white/70 prose-li:text-white/70
            prose-strong:text-white/90
            prose-hr:border-white/15">
            <ReactMarkdown>{result.advisory}</ReactMarkdown>
          </div>

          {/* Sources accordion */}
          {result.sources.length > 0 && (
            <div className="border-t border-white/10">
              <button
                onClick={() => setSourcesOpen(!sourcesOpen)}
                className="w-full flex items-center justify-between px-4 py-3 text-sm text-white/50 hover:text-white/80 transition"
              >
                <span className="flex items-center gap-2">
                  <BookOpen size={13} />
                  FAO Sources ({result.sources.length})
                </span>
                {sourcesOpen ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
              </button>
              {sourcesOpen && (
                <ul className="px-4 pb-4 space-y-1">
                  {result.sources.map((src) => (
                    <li key={src} className="text-xs text-white/40 font-mono pl-2 border-l border-violet-500/40">
                      {src}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}

      {/* Skeleton while loading */}
      {loading && (
        <div className="rounded-2xl bg-white/5 border border-white/10 p-4">
          <SkeletonAdvisory />
        </div>
      )}
    </div>
  );
}
