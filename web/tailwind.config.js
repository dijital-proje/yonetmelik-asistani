/** Semantic colours come from CSS variables (see src/index.css) so light and dark share one set of classes. */
const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "media",
  theme: {
    extend: {
      colors: {
        paper: token("paper"),
        surface: token("surface"),
        sunken: token("sunken"),
        ink: token("ink"),
        muted: token("muted"),
        line: token("line"),
        brand: { DEFAULT: token("brand"), strong: token("brand-strong"), soft: token("brand-soft"), on: token("on-brand") },
        accent: { DEFAULT: token("accent"), soft: token("accent-soft") },
        ok: { DEFAULT: token("ok"), soft: token("ok-soft") },
        warn: { DEFAULT: token("warn"), soft: token("warn-soft") },
        danger: { DEFAULT: token("danger"), soft: token("danger-soft") },
        plum: { DEFAULT: token("plum"), soft: token("plum-soft") },
      },
      fontFamily: {
        sans: ["system-ui", "-apple-system", "Segoe UI", "Roboto", "Helvetica Neue", "Arial", "sans-serif"],
        display: ["Iowan Old Style", "Palatino Linotype", "Palatino", "Book Antiqua", "Georgia", "serif"],
      },
      boxShadow: {
        card: "0 1px 2px rgb(var(--shadow) / 0.05), 0 6px 18px -8px rgb(var(--shadow) / 0.12)",
        lift: "0 2px 4px rgb(var(--shadow) / 0.06), 0 18px 36px -14px rgb(var(--shadow) / 0.26)",
      },
      keyframes: {
        "fade-up": { from: { opacity: "0", transform: "translateY(10px)" }, to: { opacity: "1", transform: "none" } },
        "fade-in": { from: { opacity: "0" }, to: { opacity: "1" } },
        "scale-in": { from: { opacity: "0", transform: "scale(0.96) translateY(6px)" }, to: { opacity: "1", transform: "none" } },
        "slide-in": { from: { opacity: "0", transform: "translateX(14px)" }, to: { opacity: "1", transform: "none" } },
        grow: { from: { transform: "scaleX(0)" }, to: { transform: "scaleX(1)" } },
        shimmer: { from: { backgroundPosition: "200% 0" }, to: { backgroundPosition: "-200% 0" } },
        blink: { "0%, 100%": { opacity: "1" }, "50%": { opacity: "0" } },
        highlight: {
          "0%": { boxShadow: "0 0 0 0 rgb(var(--accent) / 0.55)" },
          "100%": { boxShadow: "0 0 0 14px rgb(var(--accent) / 0)" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.45s cubic-bezier(0.2, 0.7, 0.2, 1) backwards",
        "fade-in": "fade-in 0.25s ease-out both",
        "scale-in": "scale-in 0.24s cubic-bezier(0.2, 0.7, 0.2, 1) backwards",
        "slide-in": "slide-in 0.4s cubic-bezier(0.2, 0.7, 0.2, 1) backwards",
        page: "fade-up 0.35s cubic-bezier(0.2, 0.7, 0.2, 1) backwards",
        grow: "grow 0.8s cubic-bezier(0.2, 0.7, 0.2, 1) both",
        shimmer: "shimmer 1.6s linear infinite",
        blink: "blink 1s steps(1) infinite",
        highlight: "highlight 0.9s ease-out 2",
      },
    },
  },
  plugins: [],
};
