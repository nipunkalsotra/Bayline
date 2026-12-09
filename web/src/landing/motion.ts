import { useEffect, useRef, useState } from 'react'

const reducedMotion = '(prefers-reduced-motion: reduce)'

export function useMotionAvailable() {
  const [available, setAvailable] = useState(() => !matchMedia(reducedMotion).matches && !document.hidden)

  useEffect(() => {
    const preference = matchMedia(reducedMotion)
    const update = () => setAvailable(!preference.matches && !document.hidden)
    update()
    preference.addEventListener('change', update)
    document.addEventListener('visibilitychange', update)
    return () => {
      preference.removeEventListener('change', update)
      document.removeEventListener('visibilitychange', update)
    }
  }, [])
  return available
}

export function useExampleCycle(count: number, duration: number, motion: boolean) {
  const ref = useRef<HTMLElement>(null)
  const [visible, setVisible] = useState(false)
  const [manual, setManual] = useState(false)
  const [selected, setSelected] = useState(0)

  useEffect(() => {
    if (!ref.current || !('IntersectionObserver' in window)) return
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { threshold: .25 })
    observer.observe(ref.current)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    if (!visible || manual || !motion) return
    const timer = window.setInterval(() => setSelected(current => (current + 1) % count), duration)
    return () => window.clearInterval(timer)
  }, [count, duration, manual, motion, visible])

  return {
    ref, selected, manual,
    pause: () => setManual(true),
    select: (index: number) => { setManual(true); setSelected(index) },
  }
}
