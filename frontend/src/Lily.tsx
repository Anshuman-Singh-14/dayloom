import { useId } from 'react'

// A fleur-de-lis, in a square of 100 by 100. icon.py draws the app's icon from the same paths.
const middle = [
  'M50 .5C52.8 9 61.2 19 61.2 29.5C61.2 41 53.8 48 52.7 66L47.3 66C46.2 48 38.8 41 38.8 29.5C38.8 19 47.2 9 50 .5Z',
  'M43 67.6C47.7 68.5 52.3 68.5 57 67.6C58.2 69.9 58.2 72.1 57 74.4C52.3 73.6 47.7 73.6 43 74.4C41.8 72.1 41.8 69.9 43 67.6Z',
  'M48 76L52 76C52 83 53 88 57 91.3C53.5 92.3 51.3 95 50 99.5C48.7 95 46.5 92.3 43 91.3C47 88 48 83 48 76Z',
]
const right = [
  'M54.2 66C55.3 51 64 39.5 75.5 39.5C86 39.5 91.5 46.5 91 54.5C90.5 62.5 85 69.5 76.5 71C79.5 64 80 54.5 72.5 53C64.5 51.5 58.8 58.5 57.4 66Z',
  'M54 76.3C55 84.5 61 88 66 85C71.5 81.5 71 74 64.5 71C66 77 62.5 81.5 57.5 76.3Z',
]
const half = right.map((path) => <path key={path} d={path} />)

type Props = {
  // logo is the app's small icon, sun has a ring around it, and the last two are for Nozick's popups
  look?: 'plain' | 'logo' | 'sun' | 'listening' | 'speaking'
  className?: string
}

/** Dayloom's flower. It's only decoration, so screen readers skip it. */
export function Lily({ look = 'plain', className }: Props) {
  const colours = useId()
  const edge = { plain: 0, logo: 4, sun: 30, listening: 20, speaking: 20 }[look] // the space around the flower
  return (
    <svg className={className} viewBox={`${-edge} ${-edge} ${100 + 2 * edge} ${100 + 2 * edge}`} aria-hidden="true">
      <linearGradient id={colours} gradientUnits="userSpaceOnUse" x2="0" y2="100">
        <stop stopColor="#ff86bf" />
        <stop offset="1" stopColor="#b26bff" />
      </linearGradient>
      {look === 'logo' && <rect x="-4" y="-4" width="108" height="108" rx="24" fill="#2a1248" />}
      {look === 'sun' && <circle cx="50" cy="50" r="66" fill="none" stroke="#ff5fa8" strokeWidth="3" />}
      {look === 'listening' && (
        <g fill="none" stroke="#ff86bf" strokeWidth="4" strokeLinecap="round">
          <path d="M102 32Q110 50 102 68M-2 32Q-10 50 -2 68" opacity="0.7" />
          <path d="M112 25Q123 50 112 75M-12 25Q-23 50 -12 75" opacity="0.35" />
        </g>
      )}
      <g fill={`url(#${colours})`} stroke={look === 'logo' ? `url(#${colours})` : undefined} strokeWidth="2">
        {middle.map((path) => (
          <path key={path} d={path} />
        ))}
        {half}
        <g transform="matrix(-1 0 0 1 100 0)">{half}</g>
      </g>
    </svg>
  )
}
