import { ArrowUpRight, CalendarCheck, CalendarDays, TriangleAlert } from 'lucide-react'
import styles from '../Landing.module.css'
import { useExampleCycle } from './motion'

const scenarios = [
  {
    title: 'Service request', before: 'Thursday dopahar', evidence: 'service book kar do.',
    icon: CalendarDays, outcomeIcon: CalendarCheck, label: 'Customer-approved request',
    result: 'Thursday afternoon', detail: 'Check availability before confirming the booking.',
  },
  {
    title: 'Urgent concern', before: '', evidence: 'Brakes bilkul kaam nahi kar rahe.',
    icon: TriangleAlert, outcomeIcon: TriangleAlert, label: 'Safety concern',
    result: 'Needs manager’s attention', detail: 'Customer reports a potentially serious safety concern.',
  },
  {
    title: 'Sales opportunity', before: 'Purani gaadi', evidence: 'exchange mein kitna milega?',
    icon: ArrowUpRight, outcomeIcon: ArrowUpRight, label: 'Sales opportunity',
    result: 'Vehicle exchange', detail: 'Genuine customer interest in an exchange.',
  },
]

const connections = [
  'M0 49 C78 49 65 148 146 148',
  'M0 148 H146',
  'M0 247 C78 247 65 148 146 148',
]

export function ConversationShowcase({ motion }: { motion: boolean }) {
  const { ref, selected, manual, pause, select } = useExampleCycle(scenarios.length, 4900, motion)
  const { outcomeIcon: OutcomeIcon, label, result, detail } = scenarios[selected]

  return <section ref={ref} id="how-it-works" className={`${styles.scene} ${styles.workflow}`} aria-labelledby="workflow-title" tabIndex={-1}>
    <div className={styles.wrap}>
      <header className={styles.centered} data-reveal>
        <p className={styles.eyebrow}>From message to action</p>
        <h2 id="workflow-title">One conversation.<br /><span className={styles.gold}>One clear <em className={styles.cyan}>next step.</em></span></h2>
        <p className={styles.lead}>Read the customer’s words. Find the right action. Keep the original evidence.</p>
      </header>
      <div className={styles.flow} data-reveal onFocusCapture={pause}>
        <div className={styles.scenarioList} role="group" aria-label="Select an illustrative scenario">
          {scenarios.map(({ title, before, evidence, icon: Icon }, index) => <button type="button" key={title}
            aria-pressed={selected === index} aria-controls="scenario-outcome" onClick={() => select(index)}>
            <span className={styles.sceneIcon}><Icon size={20} aria-hidden="true" /></span>
            <span><span className={styles.eyebrow}>{title}</span>
              <span className={styles.sourceQuote} lang="hi-Latn">“{before && `${before} `}<mark>{evidence}</mark>”</span>
            </span>
          </button>)}
        </div>
        <svg className={styles.connectors} viewBox="0 0 146 296" preserveAspectRatio="none" aria-hidden="true">
          {connections.map(path => <path key={path} d={path} />)}
          <path key={`signal-${selected}`} className={styles.activeWire} d={connections[selected]} pathLength="1" />
          <path key={selected} className={styles.wirePulse} d={connections[selected]} pathLength="100" />
          <circle cx="145" cy="148" r="3" />
        </svg>
        <div id="scenario-outcome" className={styles.outcome} aria-live={manual ? 'polite' : 'off'} aria-atomic="true">
          <div key={selected} className={styles.outcomeContent}>
            <span className={styles.sceneIcon}><OutcomeIcon size={23} aria-hidden="true" /></span>
            <div>
              <p className={styles.eyebrow}>{label}</p>
              <h3>{result}</h3>
              <p>{detail}</p>
            </div>
          </div>
        </div>
      </div>
      <p className={styles.demoNote}>Illustrative scenarios · No live actions</p>
    </div>
  </section>
}
