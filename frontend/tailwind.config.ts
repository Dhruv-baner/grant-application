import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#12202B",
        paper: "#F4F6F7",
        rule: "#D5DCE0",
        steel: "#5B6B77",
        signal: "#0B6E5F",
        flag: "#B45309",
        fail: "#B42318",
      },
      fontFamily: {
        sans: ['"Schibsted Grotesk Variable"', "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
export default config;
