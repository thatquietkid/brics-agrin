// Mock leaflet for jest (no DOM/window required)
module.exports = {
  Icon: {
    Default: {
      prototype: {},
      mergeOptions: () => {},
    },
  },
  map: () => ({ on: () => {}, remove: () => {} }),
  tileLayer: () => ({ addTo: () => {} }),
  marker: () => ({ addTo: () => {}, on: () => {} }),
};
