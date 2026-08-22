"use client";

import { useState, useCallback } from "react";
import { MapPin, Loader2, Sprout } from "lucide-react";
import LocationMap from "@/components/LocationMap";
import EnvironmentalPanel from "@/components/EnvironmentalPanel";
import DiagnosticPanel from "@/components/DiagnosticPanel";
import AdvisoryPanel from "@/components/AdvisoryPanel";
import { getEnvironment, EnvironmentResponse, DiagnoseResponse } from "@/lib/api";

const DEFAULT_LAT = 28.6139;
const DEFAULT_LNG = 77.2090;

type Tab = "environment" | "diagnose" | "advisory";

const TABS: { id: Tab; label: string; icon: string }[] = [
  { id: "environment", label: "Environment", icon: "🌍" },
  { id: "diagnose", label: "Diagnose", icon: "🔬" },
  { id: "advisory", label: "Advisory", icon: "📋" },
];

export default function HomePage() {
  const [lat, setLat] = useState(DEFAULT_LAT);
  const [long, setLong] = useState(DEFAULT_LNG);
  const [activeTab, setActiveTab] = useState<Tab>("environment");

  const [envData, setEnvData] = useState<EnvironmentResponse | null>(null);
  const [envLoading, setEnvLoading] = useState(false);
  const [envError, setEnvError] = useState<string | null>(null);

  const [diagResult, setDiagResult] = useState<DiagnoseResponse | null>(null);

  const fetchEnvironment = useCallback(async (newLat: number, newLng: number) => {
    setEnvLoading(true);
    setEnvError(null);
    try {
      const data = await getEnvironment(newLat, newLng);
      setEnvData(data);
    } catch (e: unknown) {
      if (e instanceof Error) setEnvError(e.message);
      else setEnvError("Failed to fetch environmental data. Backend may be unavailable (503).");
    } finally {
      setEnvLoading(false);
    }
  }, []);

  const handleLocationChange = useCallback((newLat: number, newLng: number) => {
    setLat(newLat);
    setLong(newLng);
    fetchEnvironment(newLat, newLng);
    setActiveTab("environment");
  }, [fetchEnvironment]);

  const handleDiagnosed = useCallback((result: DiagnoseResponse) => {
    setDiagResult(result);
    // Auto-switch to advisory tab after diagnosis
    setTimeout(() => setActiveTab("advisory"), 600);
  }, []);

  return (
    <div className="min-h-screen bg-[#0f1117] text-white" style={{ fontFamily: "'Inter', sans-serif" }}>
      {/* Header */}
      <header className="border-b border-white/10 bg-black/30 backdrop-blur-xl sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center">
            <Sprout size={16} className="text-white" />
          </div>
          <div>
            <h1 className="text-white font-bold text-sm leading-none">BRICS AgriN</h1>
            <p className="text-white/40 text-xs">Digital Agriculture Network</p>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <span className="text-xs text-white/30 font-mono">
              {lat.toFixed(4)}, {long.toFixed(4)}
            </span>
            {envLoading && <Loader2 size={14} className="text-emerald-400 animate-spin" />}
            {envData && !envLoading && (
              <span className="w-2 h-2 rounded-full bg-emerald-400" title="Environmental data loaded" />
            )}
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 py-5">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* Left — Map */}
          <div className="space-y-4">
            <div>
              <h2 className="text-white/80 font-semibold text-sm mb-1 flex items-center gap-2">
                <MapPin size={14} className="text-emerald-400" />
                Field Location
              </h2>
              <p className="text-white/30 text-xs">Click or drag the marker to pin your field location.</p>
            </div>
            <div className="rounded-2xl overflow-hidden border border-white/10 shadow-2xl" style={{ height: 380 }}>
              <LocationMap lat={lat} long={long} onLocationChange={handleLocationChange} />
            </div>

            {/* Lat/Long manual input */}
            <div className="flex gap-3">
              {(["Latitude", "Longitude"] as const).map((field) => (
                <div key={field} className="flex-1">
                  <label className="text-white/40 text-xs mb-1 block">{field}</label>
                  <input
                    type="number"
                    step="0.0001"
                    value={field === "Latitude" ? lat : long}
                    onChange={(e) => {
                      const val = parseFloat(e.target.value);
                      if (isNaN(val)) return;
                      const newLat = field === "Latitude" ? val : lat;
                      const newLng = field === "Longitude" ? val : long;
                      setLat(newLat);
                      setLong(newLng);
                    }}
                    onBlur={() => fetchEnvironment(lat, long)}
                    className="w-full bg-white/5 border border-white/15 rounded-lg px-3 py-2 text-sm text-white
                      focus:outline-none focus:border-emerald-400/60 focus:bg-white/8 transition"
                  />
                </div>
              ))}
              <div className="flex items-end">
                <button
                  onClick={() => fetchEnvironment(lat, long)}
                  className="px-4 py-2 rounded-lg bg-emerald-500/20 text-emerald-300 text-sm border border-emerald-500/30
                    hover:bg-emerald-500/30 transition flex items-center gap-2"
                >
                  {envLoading ? <Loader2 size={14} className="animate-spin" /> : "Fetch"}
                </button>
              </div>
            </div>
          </div>

          {/* Right — Tabbed panels */}
          <div className="space-y-4">
            {/* Tab bar */}
            <div className="flex gap-1 p-1 rounded-xl bg-white/5 border border-white/10">
              {TABS.map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex-1 py-2 px-3 rounded-lg text-sm font-medium transition-all duration-200
                    ${activeTab === tab.id
                      ? "bg-white/15 text-white shadow"
                      : "text-white/40 hover:text-white/70"
                    }`}
                >
                  {tab.icon} {tab.label}
                </button>
              ))}
            </div>

            {/* Panel content */}
            <div className="rounded-2xl bg-white/[0.03] border border-white/10 p-5 min-h-[400px]">
              {activeTab === "environment" && (
                <EnvironmentalPanel data={envData} loading={envLoading} error={envError} />
              )}
              {activeTab === "diagnose" && (
                <DiagnosticPanel onDiagnosed={handleDiagnosed} />
              )}
              {activeTab === "advisory" && (
                <AdvisoryPanel
                  lat={lat}
                  long={long}
                  diagnosticId={diagResult?.diagnostic_id ?? null}
                  crop={diagResult?.crop ?? null}
                />
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
