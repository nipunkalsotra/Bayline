import styles from '../Landing.module.css'
import { CockpitLink, WorkflowLink } from './LandingChrome'

const capabilities = [
  ['Book', 'Customer-approved service'],
  ['Care', 'Urgent concerns surfaced'],
  ['Discover', 'Genuine sales opportunities'],
]

export function CinematicHero() {
  return <section className={`${styles.hero} ${styles.scene}`} aria-labelledby="landing-title">
    <div className={styles.heroStage}>
      <picture className={styles.heroArtwork}>
        <source media="(max-width: 900px)" srcSet="/landing/studio-mobile.webp" width="900" height="423" />
        <img src="/landing/studio-1440.webp" srcSet="/landing/studio-1440.webp 1440w, /landing/studio-2082.webp 2082w"
          sizes="100vw" width="2082" height="554" fetchPriority="high"
          alt="Black sports car in a dark studio, with white light overhead and faint cyan reflections" />
      </picture>
      <div className={styles.heroCopy}>
        <p className={styles.eyebrow}>The intelligent automotive service desk</p>
        <h1 id="landing-title">
          <span>Every service</span>{' '}
          <span>conversation.</span>{' '}
          <span className={styles.gold}>Accounted for.</span>
        </h1>
        <p className={styles.lead}>Turn customer messages into confirmed service bookings, urgent follow-ups and genuine sales opportunities.</p>
        <div className={styles.actions}><CockpitLink /><WorkflowLink /></div>
      </div>
    </div>
    <ul className={`${styles.capabilityStrip} ${styles.wrap}`} aria-label="What Bayline does">
      {capabilities.map(([label, description], index) => <li key={label}>
        <span className={styles.eyebrow}>0{index + 1} / {label}</span>
        <span>{description}</span>
      </li>)}
    </ul>
  </section>
}
