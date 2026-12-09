import { Pause, Play } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import styles from '../Landing.module.css'

const brands = [
  ['Tata', 'tata', 95, 64],
  ['Bajaj', 'bajaj', 315, 64],
  ['Chetak', 'chetak', 580, 64],
  ['KTM', 'ktm', 203, 64],
  ['Royal Enfield', 'royal-enfield', 483, 64],
  ['Ather', 'ather', 505, 64],
  ['Nissan', 'nissan', 76, 64],
  ['Ashok Leyland', 'ashok-leyland', 213, 64],
] as const

export function AutomotiveMarquee({ paused, onToggle }: { paused: boolean; onToggle: () => void }) {
  const sequence = useRef<HTMLUListElement>(null)
  const [cycle, setCycle] = useState(0)

  useEffect(() => {
    const list = sequence.current
    if (!list || !('ResizeObserver' in window)) return
    const observer = new ResizeObserver(() => setCycle(list.getBoundingClientRect().width / 46))
    observer.observe(list)
    return () => observer.disconnect()
  }, [])

  const renderBrands = (duplicate: boolean) => brands.map(([name, file, width, height]) => <li key={file}>
    <img src={`/landing/brands/${file}.webp`} alt={duplicate ? '' : name} width={width} height={height} />
  </li>)

  return <section className={`${styles.marquee} ${styles.scene}`} aria-label="Dealership brands on Trackaroo">
    <div className={`${styles.marqueeHead} ${styles.wrap}`}>
      <p>Dealers of these brands run on <a href="https://www.trackaroo.in/" target="_blank" rel="noopener noreferrer">Trackaroo</a>.</p>
      <button type="button" className={styles.motionToggle} onClick={onToggle} aria-pressed={paused}>
        {paused ? <Play size={14} aria-hidden="true" /> : <Pause size={14} aria-hidden="true" />}
        Pause motion
      </button>
    </div>
    <div className={styles.marqueeWindow} tabIndex={0} role="group" aria-label="Automotive brand logos">
      <div className={styles.marqueeTrack} style={cycle ? { animationDuration: `${cycle}s` } : undefined} data-measured={cycle > 0}>
        <ul ref={sequence} className={styles.marqueeSequence}>{renderBrands(false)}</ul>
        <ul className={styles.marqueeSequence} aria-hidden="true">{renderBrands(true)}</ul>
      </div>
    </div>
  </section>
}
