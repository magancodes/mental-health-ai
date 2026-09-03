/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{js,jsx}", "./components/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0A0A0B",
        panel: "#161618",
        panel2: "#1E1E22",
        panel3: "#26262B",
        fg: "#F4F2ED",
        dim: "#9C9AA2",
        faint: "#6A6870",
        lime: "#DCF35A",
        purple: "#6B3DF5",
        purples: "#A78BFA",
        pink: "#F2A3D6",
        green: "#2ED7A2",
        greendeep: "#0E3A31",
        alarm: "#FF5A45",
        alarmink: "#1A0F0D",
        caution: "#F7B54A",
        cream: "#EFE6D6",
        mint: "#D6EFE1",
        line: "rgba(255,255,255,0.10)",
        line2: "rgba(255,255,255,0.18)",
      },
      borderColor: {
        DEFAULT: "rgba(255,255,255,0.10)",
      },
      fontFamily: {
        serif: ["var(--font-serif)", "Tobias", "Cormorant Garamond", "Georgia", "serif"],
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      borderRadius: {
        pill: "34px",
        card: "22px",
        panel: "14px",
      },
    },
  },
  plugins: [],
};
