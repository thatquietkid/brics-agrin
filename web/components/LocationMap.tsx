"use client";

import dynamic from "next/dynamic";

// Leaflet must be loaded client-side only (requires `window`)
const LeafletMap = dynamic(() => import("./LeafletMapInner"), {
  ssr: false,
  loading: () => (
    <div className="w-full h-full rounded-2xl bg-white/5 animate-pulse flex items-center justify-center">
      <span className="text-white/40 text-sm">Loading map…</span>
    </div>
  ),
});

interface LocationMapProps {
  lat: number;
  long: number;
  onLocationChange: (lat: number, long: number) => void;
}

export default function LocationMap({ lat, long, onLocationChange }: LocationMapProps) {
  return <LeafletMap lat={lat} long={long} onLocationChange={onLocationChange} />;
}
