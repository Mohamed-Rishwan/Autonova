module.exports = {
  testMatch: ["**/*.test.js", "**/*.test.ts"],
  testEnvironment: "jsdom",
  transform: { "^.+\\.(js|jsx|ts|tsx)$": "babel-jest" },
  transformIgnorePatterns: [],
};
