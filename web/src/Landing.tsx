import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { AutomotiveMarquee } from './landing/AutomotiveMarquee'
import { CinematicHero } from './landing/CinematicHero'
import { CockpitShowcase } from './landing/CockpitShowcase'
import { ConversationShowcase } from './landing/ConversationShowcase'
import { ClosingCTA, HumanOversight, ServiceFloor } from './landing/EditorialSections'
import { LandingFooter, LandingNavigation } from './landing/LandingChrome'
import { MultilingualShowcase } from './landing/MultilingualShowcase'
import { useMotionAvailable } from './landing/motion'
import styles from './Landing.module.css'

export function Landing() {
  const root = useRef<HTMLDivElement>(null)
  const [paused, setPaused] = useState(false)
  const motion = useMotionAvailable() && !paused

  useLayoutEffect(() => {
    const id = window.location.hash.slice(1)
    if (id) document.getElementById(id)?.scrollIntoView({ behavior: 'instant' })
  }, [])

  useEffect(() => {
    const page = root.current
    if (!page || !('IntersectionObserver' in window)) return
    const scenes = new IntersectionObserver(entries => {
      for (const entry of entries) entry.target.toggleAttribute('data-visible', entry.isIntersecting)
    })
    const reveals = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue
        entry.target.setAttribute('data-revealed', '')
        reveals.unobserve(entry.target)
      }
    }, { rootMargin: '0px 0px -24px 0px' })
    page.querySelectorAll(`.${styles.scene}`).forEach(section => scenes.observe(section))
    page.querySelectorAll('[data-reveal]').forEach(element => reveals.observe(element))
    const top = new IntersectionObserver(([entry]) => {
      page.toggleAttribute('data-scrolled', !entry.isIntersecting)
    })
    const marker = page.querySelector(`.${styles.topMarker}`)
    if (marker) top.observe(marker)
    return () => { scenes.disconnect(); reveals.disconnect(); top.disconnect() }
  }, [])

  return <div ref={root} className={styles.landing} data-motion={motion ? 'playing' : 'paused'}>
    <span className={styles.topMarker} aria-hidden="true" />
    <LandingNavigation />
    <main id="landing-main" tabIndex={-1}>
      <CinematicHero />
      <AutomotiveMarquee paused={paused} onToggle={() => setPaused(value => !value)} />
      <ConversationShowcase motion={motion} />
      <ServiceFloor />
      <MultilingualShowcase motion={motion} />
      <HumanOversight />
      <CockpitShowcase />
      <ClosingCTA />
    </main>
    <LandingFooter />
  </div>
}
