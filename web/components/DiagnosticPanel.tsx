"use client";

import { useCallback, useRef, useState } from "react";
import { Upload, X, Camera, CheckCircle, AlertTriangle } from "lucide-react";
import { diagnoseImage, formatClassName, DiagnoseResponse } from "@/lib/api";

const ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 10 * 1024 * 1024; // 10 MB

interface Props {
  onDiagnosed: (result: DiagnoseResponse) => void;
}

function ConfidenceBar({ label, confidence, rank }: { label: string; confidence: number; rank: number }) {
  const colors = ["from-emerald-500 to-teal-400", "from-amber-500 to-orange-400", "from-slate-400 to-slate-300"];
  return (
    <div className="space-y-1">
      <div className="flex justify-between items-center">
        <span className="text-sm text-white/80 font-medium">{label}</span>
        <span className="text-sm font-bold text-white">{(confidence * 100).toFixed(1)}%</span>
      </div>
      <div className="h-2 rounded-full bg-white/10 overflow-hidden">
        <div
          className={`h-full rounded-full bg-gradient-to-r ${colors[rank]} transition-all duration-700`}
          style={{ width: `${confidence * 100}%` }}
        />
      </div>
    </div>
  );
}

export default function DiagnosticPanel({ onDiagnosed }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [result, setResult] = useState<DiagnoseResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const validate = (f: File): string | null => {
    if (!ALLOWED_TYPES.includes(f.type))
      return `Invalid file type: ${f.type}. Only JPEG, PNG, WebP allowed.`;
    if (f.size > MAX_BYTES)
      return `File too large: ${(f.size / 1e6).toFixed(1)} MB. Max 10 MB.`;
    return null;
  };

  const handleFile = useCallback((f: File) => {
    const err = validate(f);
    if (err) { setValidationError(err); return; }
    setValidationError(null);
    setError(null);
    setResult(null);
    setFile(f);
    setPreview(URL.createObjectURL(f));
  }, []);

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const f = e.dataTransfer.files[0];
    if (f) handleFile(f);
  }, [handleFile]);

  const submit = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);
    try {
      const res = await diagnoseImage(file);
      setResult(res);
      onDiagnosed(res);
    } catch (e: unknown) {
      if (e instanceof Error) setError(e.message);
      else setError("Diagnosis failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    setFile(null); setPreview(null); setResult(null);
    setError(null); setValidationError(null);
  };

  return (
    <div className="space-y-4">
      {/* Drop zone */}
      {!file && (
        <div
          onDrop={onDrop}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onClick={() => inputRef.current?.click()}
          className={`
            border-2 border-dashed rounded-2xl p-8 cursor-pointer transition-all duration-200 text-center
            ${dragOver
              ? "border-emerald-400 bg-emerald-500/10"
              : "border-white/20 bg-white/5 hover:border-white/40 hover:bg-white/10"
            }
          `}
        >
          <div className="flex flex-col items-center gap-3">
            <div className="w-14 h-14 rounded-full bg-emerald-500/20 flex items-center justify-center">
              <Upload className="text-emerald-400" size={24} />
            </div>
            <div>
              <p className="text-white font-semibold text-sm">Drop a leaf photo here</p>
              <p className="text-white/40 text-xs mt-1">JPEG, PNG, WebP · max 10 MB</p>
            </div>
            <span className="px-4 py-1.5 rounded-lg bg-emerald-500/20 text-emerald-300 text-xs font-medium border border-emerald-500/30">
              Browse files
            </span>
          </div>
          <input
            ref={inputRef}
            type="file"
            accept={ALLOWED_TYPES.join(",")}
            className="hidden"
            onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
          />
        </div>
      )}

      {/* Validation error */}
      {validationError && (
        <div className="flex items-start gap-2 p-3 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-200 text-sm">
          <AlertTriangle size={16} className="mt-0.5 flex-shrink-0" />
          {validationError}
        </div>
      )}

      {/* Preview */}
      {file && preview && (
        <div className="rounded-2xl overflow-hidden border border-white/15 relative">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={preview} alt="Leaf preview" className="w-full max-h-52 object-cover" />
          <button
            onClick={reset}
            className="absolute top-2 right-2 w-7 h-7 rounded-full bg-black/50 flex items-center justify-center hover:bg-black/70 transition"
          >
            <X size={14} className="text-white" />
          </button>
          <div className="p-3 bg-black/30 backdrop-blur-sm">
            <p className="text-white/60 text-xs">{file.name} · {(file.size / 1e6).toFixed(2)} MB</p>
          </div>
        </div>
      )}

      {/* Submit */}
      {file && !result && (
        <button
          onClick={submit}
          disabled={loading}
          className="w-full py-3 rounded-xl font-semibold text-sm transition-all duration-200
            bg-gradient-to-r from-emerald-500 to-teal-500
            hover:from-emerald-400 hover:to-teal-400
            disabled:opacity-50 disabled:cursor-not-allowed text-white
            flex items-center justify-center gap-2"
        >
          {loading ? (
            <>
              <div className="w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
              Analysing…
            </>
          ) : (
            <>
              <Camera size={16} />
              Run Disease Diagnosis
            </>
          )}
        </button>
      )}

      {/* API error */}
      {error && (
        <div className="p-3 rounded-xl bg-red-500/15 border border-red-500/30 text-red-200 text-sm">
          <p className="font-semibold mb-1">⚠ Diagnosis failed</p>
          <p className="text-red-300/70 text-xs">{error}</p>
        </div>
      )}

      {/* Results */}
      {result && (
        <div className="rounded-2xl bg-white/5 border border-white/10 p-4 space-y-4">
          <div className="flex items-center gap-2">
            <CheckCircle size={16} className="text-emerald-400" />
            <span className="text-white font-semibold text-sm">Diagnosis Complete</span>
            <span className="ml-auto text-xs text-white/40 font-mono">{String(result.diagnostic_id).slice(0, 8)}…</span>
          </div>
          <div className="space-y-3">
            {result.top3.map((pred, i) => (
              <ConfidenceBar
                key={pred.class}
                label={formatClassName(pred.class)}
                confidence={pred.confidence}
                rank={i}
              />
            ))}
          </div>
          <button
            onClick={reset}
            className="text-xs text-white/30 hover:text-white/60 transition"
          >
            Upload another image →
          </button>
        </div>
      )}
    </div>
  );
}
