/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        graphite: {
          950: '#080A0C',
          900: '#0B0D10',
          850: '#101318',
          800: '#141820',
          750: '#191E28',
          700: '#232834',
          600: '#2E3545',
        },
        motorsport: {
          red: '#E10600',
          redHover: '#FF1E17',
          green: '#00D26A',
          amber: '#F59E0B',
          blue: '#38BDF8',
          purple: '#A855F7',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
};
