// Mock react-leaflet for jest
module.exports = {
  MapContainer: ({ children }) => children,
  TileLayer: () => null,
  Marker: () => null,
  useMapEvents: () => null,
};
