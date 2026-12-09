import styles from '../Landing.module.css'
import { useExampleCycle } from './motion'

const languages = [
  { name: 'English', symbol: 'A', code: 'en', quote: 'Book my service for Thursday afternoon.' },
  { name: 'Hindi', symbol: 'अ', code: 'hi', quote: 'गुरुवार दोपहर की सर्विस बुक कर दीजिए।' },
  { name: 'Hinglish', symbol: 'A·अ', code: 'hi-Latn', quote: 'Thursday dopahar service book kar do.' },
]

export function MultilingualShowcase({ motion }: { motion: boolean }) {
  const { ref, selected, manual, pause, select } = useExampleCycle(languages.length, 5200, motion)
  const example = languages[selected]

  return <section ref={ref} className={`${styles.scene} ${styles.languages}`} aria-labelledby="languages-title">
    <div className={`${styles.wrap} ${styles.languageLayout}`}>
      <div className={styles.languageCopy} data-reveal onFocusCapture={pause}>
        <p className={styles.eyebrow}>Built for Indian conversations</p>
        <h2 id="languages-title">Different<br /> languages.<br /><em className={styles.gold}>Same<br /> understanding.</em></h2>
        <div className={styles.cyanRule} aria-hidden="true" />
        <p className={styles.lead}>English, Hindi and Hinglish — one familiar service workflow.</p>
        <div className={styles.languageButtons} role="group" aria-label="Example language">
          {languages.map(({ name }, index) => <button key={name} type="button" aria-pressed={selected === index}
            aria-controls="language-example" onClick={() => select(index)}>{name}</button>)}
        </div>
      </div>
      <div className={styles.languageStage} data-reveal>
        <div className={styles.orbitScene}>
          <img className={styles.orbitCar} src="/landing/orbit-car.webp" loading="lazy" decoding="async"
            width="1030" height="446" alt="Black sports car surrounded by orbital tracks" />
          <svg className={styles.orbits} viewBox="0 0 660 365" aria-hidden="true">
            <ellipse cx="331" cy="180" rx="306" ry="128" transform="rotate(-12 331 180)" pathLength="1" />
            <ellipse cx="333" cy="183" rx="295" ry="144" transform="rotate(15 333 183)" pathLength="1" />
            <path className={styles.orbitPulse} d="M632 116a306 128 -12 1 1-598 128 306 128 -12 1 1 598-128" pathLength="100" />
            <path className={styles.orbitPulse} d="M618 258a295 144 15 1 1-570-150 295 144 15 1 1 570 150" pathLength="100" />
          </svg>
          <div className={styles.orbitLabels} aria-hidden="true">
            {languages.map(({ name, symbol }, index) => <span key={name} data-active={selected === index}>
              <b>{symbol}</b> {name}
            </span>)}
          </div>
        </div>
        <div className={styles.languageExample} id="language-example" aria-live={manual ? 'polite' : 'off'} aria-atomic="true">
          <p className={styles.eyebrow}>Illustrative customer request</p>
          <blockquote key={selected} lang={example.code}>“{example.quote}”</blockquote>
          <p><span className={styles.cyan}>Service request</span> · Thursday afternoon</p>
        </div>
      </div>
    </div>
  </section>
}
