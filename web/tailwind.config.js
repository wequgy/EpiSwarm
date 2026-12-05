/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Lufga"', '"Plus Jakarta Sans"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        lime: {
          accent: '#BEF54D',
          hover: '#AEEC35',
          soft: '#F2FCD8',
        },
        graphite: '#0F0F0F',
        periwinkle: {
          DEFAULT: '#8A8BFE',
          soft: '#EEEEFF',
          border: '#C9CAFD',
        },
        lavender: {
          DEFAULT: '#D0CDDB',
          canvas: '#F5F4F8',
          surface: '#F0EFF5',
          border: '#E6E4EC',
          muted: '#777582',
        },
        border: "hsl(var(--border, 255 18% 91%))",
        input: "hsl(var(--input, 255 18% 91%))",
        ring: "#8A8BFE",
        background: "#F5F4F8",
        foreground: "#0F0F0F",
        primary: {
          DEFAULT: "#BEF54D",
          foreground: "#0F0F0F",
        },
        muted: {
          DEFAULT: "#F0EFF5",
          foreground: "#777582",
        },
        accent: {
          DEFAULT: "#8A8BFE",
          foreground: "#FFFFFF",
        },
      },
    },
  },
  plugins: [],
};
