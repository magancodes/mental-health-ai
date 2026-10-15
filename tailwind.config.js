/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{js,jsx}", "./components/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#F3EBE0",
        panel: "#FFF9F2",
        panel2: "#EFE4D6",
        panel3: "#E4D7C6",
        fg: "#2A211A",
        dim: "#7A6E62",
        faint: "#A89A8C",
        lime: "#EDC4A0",
        clay: "#C4785A",
        purple: "#B87B6A",
        purples: "#C99586",
        pink: "#E8C4B8",
        green: "#5C9B7E",
        greendeep: "#3D5C4A",
        alarm: "#D65A45",
        alarmink: "#3A1814",
        caution: "#D4A05A",
        cream: "#EFE6D6",
        mint: "#E8F0E6",
        line: "rgba(42,33,26,0.10)",
        line2: "rgba(42,33,26,0.18)",
      },
      borderColor: {
        DEFAULT: "rgba(42,33,26,0.10)",
      },
      fontFamily: {
        gilroy: ["Gilroy", "var(--font-gilroy)", "Poppins", "system-ui", "sans-serif"],
        serif: ["var(--font-serif)", "Tobias", "Cormorant Garamond", "Georgia", "serif"],
        sans: ["Gilroy", "var(--font-gilroy)", "Poppins", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      fontWeight: {
        light: "300",
      },
      borderRadius: {
        pill: "34px",
        card: "22px",
        panel: "14px",
      },
      boxShadow: {
        soft: "0 18px 50px -24px rgba(90, 55, 35, 0.28)",
        lift: "0 8px 28px -12px rgba(90, 55, 35, 0.18)",
      },
      keyframes: {
        rise: {
          from: { opacity: "0", transform: "translateY(10px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        drift: {
          "0%, 100%": { transform: "translate3d(0,0,0)" },
          "50%": { transform: "translate3d(0,-10px,0)" },
        },
      },
      animation: {
        rise: "rise 0.7s ease-out both",
        "rise-slow": "rise 0.95s ease-out both",
        drift: "drift 12s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
