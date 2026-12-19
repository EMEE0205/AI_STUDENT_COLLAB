const COLORS = ['#0369A1', '#0F766E', '#BE185D', '#B45309', '#1D6FD1', '#38BDF8']

/** A single burst of confetti. Decorative only: hidden from screen readers, and switched off
 *  by the reduced-motion setting. The message next to it carries the meaning. */
export default function Celebration({ children }) {
  return (
    <div className="relative overflow-hidden rounded-2xl bg-brand-50 border border-brand-200 p-4 sm:p-5">
      <div className="pointer-events-none absolute inset-0" aria-hidden="true">
        {Array.from({ length: 18 }).map((_, i) => (
          <span key={i} className="confetti-piece absolute top-0 block h-2.5 w-1.5 rounded-sm"
                style={{ left: `${(i * 37) % 100}%`, background: COLORS[i % COLORS.length], animationDelay: `${(i % 6) * 0.12}s` }} />
        ))}
      </div>
      <div className="relative">{children}</div>
    </div>
  )
}
