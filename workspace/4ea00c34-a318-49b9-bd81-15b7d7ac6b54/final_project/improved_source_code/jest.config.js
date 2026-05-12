module.exports = {
  testMatch: ["**/*.test.js", "**/*.test.ts"],
  testEnvironment: "node",
  transform: { "^.+\\.(js|jsx|ts|tsx)$": "babel-jest" },
};
