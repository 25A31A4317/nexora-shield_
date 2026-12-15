/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        nexora: {
          bg: "#050811",
          navy: "#0a1122",
          panel: "#10182b",
          card: "#131e36",
          cyan: "#06b6d4",
          blue: "#2563eb",
          purple: "#8b5cf6",
        },
      },
      boxShadow: {
        glow: "0 0 25px rgba(6, 182, 212, 0.14)",
        "glow-danger": "0 0 25px rgba(239, 68, 68, 0.18)",
      },
    },
  },
  plugins: [],
};
