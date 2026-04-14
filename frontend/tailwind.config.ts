import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#04101d",
        panel: "rgba(9, 18, 31, 0.82)",
        line: "rgba(151, 188, 225, 0.16)",
        text: "#eaf2ff",
        muted: "#8da3c2",
        accent: {
          DEFAULT: "#66d6ff",
          deep: "#41b8ef",
          soft: "#b8f3ff",
        },
      },
      boxShadow: {
        glow: "0 28px 90px rgba(0, 0, 0, 0.38)",
      },
      backgroundImage: {
        "radial-grid":
          "radial-gradient(circle at 1px 1px, rgba(125, 195, 255, 0.16) 1px, transparent 0)",
      },
      fontFamily: {
        display: ["Space Grotesk", "system-ui", "sans-serif"],
        mono: ["IBM Plex Mono", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
} satisfies Config;
