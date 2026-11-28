import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eef7f2",
          100: "#d6ecdf",
          500: "#1f7a4c",
          600: "#17613c",
          700: "#124d30",
        },
      },
    },
  },
  plugins: [],
};

export default config;
