"use client";

import {
  ComposedChart,
  Bar,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Area,
  AreaChart,
} from "recharts";
import { Wind, Leaf, Beaker, FlaskConical } from "lucide-react";
import type { EnvironmentResponse, DailyForecast } from "@/lib/api";

interface Props {
  data: EnvironmentResponse | null;
  loading: boolean;
  error: string | null;
}

function Skeleton() {
  return (
    <div className="space-y-4 animate-pulse">
      <div className="grid grid-cols-2 gap-3">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="h-20 rounded-xl bg-white/10" />
        ))}
      </div>
      <div className="h-40 rounded-xl bg-white/10" />
      <div className="h-40 rounded-xl bg-white/10" />
    </div>
  );
}

function SoilCard({ icon, label, value, unit, color }: {
  icon: React.ReactNode;
  label: string;
  value: number | string | null;
  unit?: string;
  color: string;
}) {
  return (
    <div className={`rounded-xl p-4 bg-gradient-to-br ${color} border border-white/10`}>
      <div className="flex items-center gap-2 mb-1 text-white/60 text-xs uppercase tracking-wider">
        {icon}
        {label}
      </div>
      <div className="text-2xl font-bold text-white">
        {value !== null && value !== undefined ? value : "—"}
        {unit && <span className="text-sm font-normal text-white/60 ml-1">{unit}</span>}
      </div>
    </div>
  );
}

export default function EnvironmentalPanel({ data, loading, error }: Props) {
  if (loading) return <Skeleton />;

  if (error) {
    return (
      <div className="rounded-xl p-4 bg-red-500/20 border border-red-500/40 text-red-200 text-sm">
        <p className="font-semibold mb-1">⚠ Environmental data unavailable</p>
        <p className="text-red-300/80">{error}</p>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="text-center text-white/40 py-12 text-sm">
        Drop a pin on the map to fetch soil & weather data.
      </div>
    );
  }

  const { soil, weather } = data;

  const chartData = weather.daily_forecast.map((d: DailyForecast) => ({
    date: d.date.slice(5), // "08-22"
    min: d.temperature_min_c,
    max: d.temperature_max_c,
    rain: d.precipitation_mm,
    et0: d.et0_mm,
  }));

  const phColor =
    (soil.ph ?? 0) < 5.5
      ? "from-red-500/20 to-red-600/10"
      : (soil.ph ?? 0) > 7.5
      ? "from-blue-500/20 to-blue-600/10"
      : "from-emerald-500/20 to-emerald-600/10";

  return (
    <div className="space-y-5">
      {/* Soil Metrics */}
      <div>
        <h3 className="text-white/70 text-xs uppercase tracking-widest font-semibold mb-3">
          Soil Health
        </h3>
        <div className="grid grid-cols-2 gap-3">
          <SoilCard
            icon={<Beaker size={12} />}
            label="pH"
            value={soil.ph}
            color={phColor}
          />
          <SoilCard
            icon={<Leaf size={12} />}
            label="Organic Carbon"
            value={soil.organic_carbon_percent}
            unit="%"
            color="from-amber-500/20 to-amber-600/10"
          />
          <SoilCard
            icon={<FlaskConical size={12} />}
            label="Nitrogen"
            value={soil.nitrogen_ppm}
            unit="ppm"
            color="from-sky-500/20 to-sky-600/10"
          />
          <SoilCard
            icon={<Wind size={12} />}
            label="Texture"
            value={soil.texture}
            color="from-violet-500/20 to-violet-600/10"
          />
        </div>
      </div>

      {/* Weather Summary */}
      <div>
        <h3 className="text-white/70 text-xs uppercase tracking-widest font-semibold mb-3">
          7-Day Temperature Forecast
        </h3>
        <div className="rounded-xl bg-white/5 border border-white/10 p-3">
          <ResponsiveContainer width="100%" height={160}>
            <AreaChart data={chartData} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
              <defs>
                <linearGradient id="tempMax" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#f97316" stopOpacity={0.4} />
                  <stop offset="95%" stopColor="#f97316" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="tempMin" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.4} />
                  <stop offset="95%" stopColor="#38bdf8" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
              <XAxis dataKey="date" tick={{ fill: "rgba(255,255,255,0.4)", fontSize: 10 }} />
              <YAxis tick={{ fill: "rgba(255,255,255,0.4)", fontSize: 10 }} />
              <Tooltip
                contentStyle={{ background: "#1e1e2e", border: "1px solid rgba(255,255,255,0.15)", borderRadius: 8, fontSize: 12 }}
                labelStyle={{ color: "rgba(255,255,255,0.7)" }}
              />
              <Area type="monotone" dataKey="max" stroke="#f97316" fill="url(#tempMax)" name="Max °C" dot={false} />
              <Area type="monotone" dataKey="min" stroke="#38bdf8" fill="url(#tempMin)" name="Min °C" dot={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div>
        <h3 className="text-white/70 text-xs uppercase tracking-widest font-semibold mb-3">
          Rainfall & ET₀ (mm)
        </h3>
        <div className="rounded-xl bg-white/5 border border-white/10 p-3">
          <ResponsiveContainer width="100%" height={140}>
            <ComposedChart data={chartData} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
              <XAxis dataKey="date" tick={{ fill: "rgba(255,255,255,0.4)", fontSize: 10 }} />
              <YAxis tick={{ fill: "rgba(255,255,255,0.4)", fontSize: 10 }} />
              <Tooltip
                contentStyle={{ background: "#1e1e2e", border: "1px solid rgba(255,255,255,0.15)", borderRadius: 8, fontSize: 12 }}
                labelStyle={{ color: "rgba(255,255,255,0.7)" }}
              />
              <Bar dataKey="rain" fill="#3b82f6" name="Rainfall mm" radius={[3, 3, 0, 0]} fillOpacity={0.7} />
              <Line type="monotone" dataKey="et0" stroke="#a78bfa" name="ET₀ mm" dot={false} strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
