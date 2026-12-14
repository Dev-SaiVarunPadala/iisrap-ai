const paths = {
  overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  activity:'M2 12h5l3-8 4 16 3-8h5',
  server:'M3 4h18v6H3z M3 14h18v6H3z M7 7h1 M7 17h1',
  chart:'M4 20V10 M10 20V4 M16 20v-7 M22 20V7',
  refresh:'M20 5v6h-6 M4 19v-6h6 M20 11a8 8 0 0 0-14-5 M4 13a8 8 0 0 0 14 5',
  open:'M21 12a9 9 0 1 1-9-9 M16 4l1 1 M20 8l.3.6 M12 8v5l3 2',
  alert:'M10.3 4a2 2 0 0 1 3.4 0l8.1 14a2 2 0 0 1-1.7 3H3.9a2 2 0 0 1-1.7-3z M12 9v4 M12 17h.01',
  check:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M8 12l3 3 5-6',
  total:'M5 4h14v16H5z M9 9h6 M9 13h6 M9 17h3',
  flask:'M9 3h6 M10 3v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3 M8 14h8',
  menu:'M3 6h18M3 12h18M3 18h18',
  help:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M9 9a3 3 0 1 1 5 2l-2 2v1 M12 17h.01',
}
export type SymbolName = keyof typeof paths
export default function Icon({name}:{name:SymbolName}) {
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]}/></svg>
}
