// jest.config.js
const nextJest = require("next/jest");

const createJestConfig = nextJest({ dir: "./" });

const customJestConfig = {
  setupFilesAfterEnv: ["@testing-library/jest-dom"],
  testEnvironment: "jest-environment-jsdom",
  moduleNameMapper: {
    "^@/(.*)$": "<rootDir>/$1",
    "^leaflet$": "<rootDir>/__mocks__/leaflet.js",
    "^react-leaflet$": "<rootDir>/__mocks__/react-leaflet.js",
  },
};

module.exports = createJestConfig(customJestConfig);

