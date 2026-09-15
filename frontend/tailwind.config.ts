import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "#0B0D0C",
        cream: {
          DEFAULT: "#F2EFE6",
          light: "#FAF8F5",
          dark: "#E3DFD3",
        },
        evergreen: {
          DEFAULT: "#20443E",
          dark: "#18362F",
          deep: "#0F241F",
          light: "#2B5A52",
        },
        lime: {
          DEFAULT: "#C5F26E",
          hover: "#B4E659",
          muted: "rgba(197, 242, 110, 0.15)",
        },
        muted: {
          DEFAULT: "#8D918D",
          light: "#A4A8A4",
          dark: "#5E635E",
        },
        line: {
          DEFAULT: "rgba(255, 255, 255, 0.10)",
          light: "rgba(255, 255, 255, 0.16)",
          dark: "rgba(24, 54, 47, 0.14)",
        },
        error: {
          DEFAULT: "#F87171",
          muted: "rgba(248,113,113,0.10)",
          border: "rgba(248,113,113,0.30)",
          text: "#FCA5A5",
        },
        card: {
          DEFAULT: "#131C18",
          deep: "#0F1613",
          hover: "#18241F",
          border: "rgba(255, 255, 255, 0.08)",
        },
      },
      fontFamily: {
        sans: [
          "Be Vietnam Pro",
          "Inter",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
        mono: [
          "JetBrains Mono",
          "Fira Code",
          "Consolas",
          "monospace",
        ],
      },
      letterSpacing: {
        tightest: "-0.04em",
        tighter: "-0.02em",
        widest: "0.2em",
      },
    },
  },
  plugins: [],
};

export default config;
