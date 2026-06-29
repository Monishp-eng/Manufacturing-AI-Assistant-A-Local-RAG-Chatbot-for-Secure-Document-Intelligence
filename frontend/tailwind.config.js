/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: [
    "./index.html",
    "./src/**/*.{js,jsx,ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: "#0a0c10", // deep navy
        secondary: "#06b6d4", // teal accent
        accent: "#f59e0b",
      },
      backdropBlur: {
        xs: "2px",
      },
    },
  },
  plugins: [],
}
