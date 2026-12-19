/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Poppins', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      colors: {
        // Sky-blue brand scale
        brand: {
          50: '#F0F9FF', 100: '#E0F2FE', 200: '#BAE6FD', 300: '#7DD3FC', 400: '#38BDF8', 500: '#0284C7', 600: '#0369A1', 700: '#075985', 800: '#0C4A6E', 900: '#0C3553',
        },
        paper: '#F3FAFF',
        ink: { DEFAULT: '#1B1233', soft: '#4B5563' },
        teal: { 700: '#0F766E', 50: '#E6F6F4' },
        // role panel colours (pastel; text on them is always dark ink)
        role: {
          ml: '#E0F2FE', frontend: '#DDEEFF', backend: '#FFF1D6',
          uiux: '#FFE0EC', presenter: '#FFE4D1', researcher: '#D9F5E8',
        },
      },
      boxShadow: {
        card: '0 1px 2px rgba(12,74,110,0.06), 0 8px 24px -12px rgba(12,74,110,0.18)',
      },
    },
  },
  plugins: [],
}
