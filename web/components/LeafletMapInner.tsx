"use client";

import { MapContainer, TileLayer, Marker, useMapEvents } from "react-leaflet";
import L from "leaflet";

// Fix default icon paths broken by webpack
delete (L.Icon.Default.prototype as unknown as Record<string, unknown>)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png",
  iconUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png",
  shadowUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png",
});

interface Props {
  lat: number;
  long: number;
  onLocationChange: (lat: number, long: number) => void;
}

function ClickHandler({ onLocationChange }: { onLocationChange: (lat: number, long: number) => void }) {
  useMapEvents({
    click(e) {
      onLocationChange(
        Math.round(e.latlng.lat * 1e6) / 1e6,
        Math.round(e.latlng.lng * 1e6) / 1e6
      );
    },
  });
  return null;
}

export default function LeafletMapInner({ lat, long, onLocationChange }: Props) {
  return (
    <MapContainer
      center={[lat, long]}
      zoom={10}
      className="w-full h-full rounded-2xl z-10"
      style={{ height: "100%" }}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Marker
        position={[lat, long]}
        draggable
        eventHandlers={{
          dragend(e) {
            const { lat, lng } = (e.target as L.Marker).getLatLng();
            onLocationChange(
              Math.round(lat * 1e6) / 1e6,
              Math.round(lng * 1e6) / 1e6
            );
          },
        }}
      />
      <ClickHandler onLocationChange={onLocationChange} />
    </MapContainer>
  );
}
