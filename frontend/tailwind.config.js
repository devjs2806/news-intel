/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        // Editorial display serif paired with a humanist sans
        display: ['"Fraunces"', 'Georgia', 'serif'],
        sans: ['"Inter Tight"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      colors: {
        ink: '#1a1a1a',
        paper: '#fbf9f4',
        muted: '#6b6359',
        rule: '#2a2620',
        accent: '#c1440e',     // ink-red, like a stamp
        positive: '#2d6a4f',
        negative: '#8b1e1e',
        neutral: '#8a7e6a',
      },
    },
  },
  plugins: [],
}