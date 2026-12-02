import type { Config } from "tailwindcss";

/* The whole palette. Eight colours, nothing else is available to the components. */
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    colors: {
      transparent: "transparent",
      white: "#FFFFFF",
      ink: "#1B1F24",
      muted: "#5B6570",
      line: "#DCE0E5",
      accent: "#1F3FBF",
      caution: "#8A5A00",
      bad: "#A32A1F",
      mark: "#FBF0CF",
    },
    /* Five sizes. */
    fontSize: {
      xs: ["12px", "16px"],
      sm: ["14px", "20px"],
      base: ["16px", "24px"],
      lg: ["20px", "28px"],
      xl: ["28px", "36px"],
    },
    fontWeight: { normal: "400", medium: "500", semibold: "600" },
    /* Square by default. Two pixels on controls only. */
    borderRadius: { none: "0", DEFAULT: "0", sm: "2px" },
    boxShadow: { none: "none" },
    extend: {
      fontFamily: { sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
export default config;
