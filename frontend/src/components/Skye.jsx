import { useEffect, useState } from 'react'
// Cut out of the SKYE reference picture, so the mascot keeps its soft glossy look.
import idle from '../assets/skye/idle.png'
import happy from '../assets/skye/happy.png'
import thinking from '../assets/skye/thinking.png'
import speaking from '../assets/skye/speaking.png'
import sleepy from '../assets/skye/sleepy.png'
import confused from '../assets/skye/confused.png'

const SLEEP_MS = 120000

/** True after two minutes without any input. */
export function useSleepy() {
  const [sleepy, setSleepy] = useState(false)
  useEffect(() => {
    let timer
    const wake = () => {
      setSleepy(false)
      clearTimeout(timer)
      timer = setTimeout(() => setSleepy(true), SLEEP_MS)
    }
    const events = ['pointerdown', 'pointermove', 'keydown', 'scroll', 'touchstart']
    events.forEach((e) => window.addEventListener(e, wake, { passive: true }))
    wake()
    return () => {
      clearTimeout(timer)
      events.forEach((e) => window.removeEventListener(e, wake))
    }
  }, [])
  return sleepy
}

const FACES = { idle, listening: idle, happy, thinking, speaking, sleepy, confused }
const MARKS = { listening: '♪', thinking: '?', confused: '??', sleepy: 'z z' }

export default function Skye({ state = 'idle', className = '' }) {
  return (
    <span className={`skye skye-${state} relative block ${className}`} data-state={state} aria-hidden="true">
      <img src={FACES[state]} alt="" draggable="false" className="skye-body block w-full aspect-square" />
      {MARKS[state] && <span className="absolute -top-1 right-0 text-sm font-bold text-brand-700">{MARKS[state]}</span>}
    </span>
  )
}
