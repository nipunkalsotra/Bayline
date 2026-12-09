import { ArrowRight, ArrowUpRight, Menu } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Brand } from '../Brand'
import styles from '../Landing.module.css'

const links = [
  { href: '#how-it-works', label: 'How it works' },
  { href: '#capabilities', label: 'Capabilities' },
]

export function CockpitLink({ label = 'Open advisor cockpit', compact = false }: { label?: string; compact?: boolean }) {
  return <a className={styles.button} href="/app" data-compact={compact || undefined}>
    {label} <ArrowUpRight size={16} aria-hidden="true" />
  </a>
}

export function LandingNavigation() {
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState('')
  const trigger = useRef<HTMLButtonElement>(null)
  const sectionLinks = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const syncHash = () => setActive(window.location.hash)
    syncHash()
    window.addEventListener('hashchange', syncHash)
    return () => window.removeEventListener('hashchange', syncHash)
  }, [])

  useEffect(() => {
    if (open) sectionLinks.current?.querySelector('a')?.focus()
  }, [open])

  return <>
    <a href="#landing-main" className={styles.skip}>Skip to content</a>
    <header className={styles.header} onKeyDown={event => {
      if (event.key === 'Escape' && open) {
        setOpen(false)
        trigger.current?.focus()
      }
    }}>
      <nav className={styles.nav} aria-label="Main navigation">
        <Brand />
        <div ref={sectionLinks} id="landing-navigation" className={styles.navLinks} data-open={open}>
          {links.map(({ href, label }) => <a key={href} href={href}
            aria-current={active === href ? 'location' : undefined} onClick={() => setOpen(false)}>{label}</a>)}
        </div>
        <CockpitLink label="Explore cockpit" compact />
        <button ref={trigger} className={styles.menu} type="button" aria-label="Section navigation"
          aria-controls="landing-navigation" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Menu size={20} aria-hidden="true" />
        </button>
      </nav>
      <span className={styles.scrollProgress} aria-hidden="true" />
    </header>
  </>
}

export function LandingFooter() {
  return <footer className={styles.footer}>
    <div className={styles.wrap}>
      <div className={styles.footerMain}>
        <div><Brand /><p>Automotive Service Intelligence</p></div>
        <nav aria-label="Footer navigation">
          {links.map(({ href, label }) => <a key={href} href={href}>{label}</a>)}
          <a href="/app">Advisor cockpit</a>
          <a href="https://github.com/nipunkalsotra/Bayline" target="_blank" rel="noopener noreferrer">
            GitHub <ArrowUpRight size={14} aria-hidden="true" />
          </a>
        </nav>
      </div>
      <p className={styles.attribution}>Trackaroo AI Engineering Internship · Round 2 <span aria-hidden="true">/</span> Nipun Kalsotra</p>
    </div>
  </footer>
}

export function WorkflowLink() {
  return <a className={`${styles.button} ${styles.outline}`} href="#how-it-works">
    See how it works <ArrowRight size={16} aria-hidden="true" />
  </a>
}
