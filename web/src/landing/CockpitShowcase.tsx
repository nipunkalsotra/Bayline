import { CalendarCheck, Check, Inbox, Quote, ShieldAlert, Tag } from 'lucide-react'
import styles from '../Landing.module.css'

const queue = [
  { initials: 'AM', name: 'Ananya M.', subject: 'Thursday service', state: 'Booked' },
  { initials: 'RS', name: 'Rohan S.', subject: 'Brake concern', state: 'Manager review' },
  { initials: 'SK', name: 'Simran K.', subject: 'Vehicle exchange', state: 'Sales opportunity' },
]

function CockpitPreview() {
  return <div className={styles.cockpitPreview} data-reveal>
    <div className={styles.previewTop}>
      <strong>Bayline</strong><span>Advisor Cockpit</span>
    </div>
    <div className={styles.previewGrid}>
      <div className={styles.previewRail} aria-hidden="true">
        <img src="/brand/bayline-monogram.svg" alt="" width="23" height="23" />
        <span><Inbox size={16} /></span><ShieldAlert size={16} /><CalendarCheck size={16} /><Tag size={16} />
      </div>
      <div className={styles.previewQueue}>
        <h3>Inbox</h3>
        <ul>
          {queue.map(({ initials, name, subject, state }, index) => <li key={initials} data-selected={index === 0}>
            <span className={styles.initials} aria-hidden="true">{initials}</span>
            <div><strong>{name}</strong><p>{subject}</p><small>{state}</small></div>
          </li>)}
        </ul>
      </div>
      <div className={styles.previewThread}>
        <h3>Ananya M.</h3>
        <div className={styles.previewCustomer}><span>Tata Nexon · Service booking</span></div>
        <blockquote lang="hi-Latn">Hi, meri car ki routine service due hai. <mark>Thursday dopahar service book kar do.</mark></blockquote>
        <blockquote>The afternoon slot is available.</blockquote>
        <div className={styles.previewBooking}>
          <Check size={15} aria-hidden="true" /><span><strong>Service booked</strong><br />Thursday · Afternoon</span>
        </div>
      </div>
      <div className={styles.previewDetails}>
        <h3 aria-label="Ticket details"><span>Details</span><span>Activity</span></h3>
        <dl>
          <dt>Vehicle</dt><dd>Tata Nexon</dd>
          <dt>Service request</dt><dd>Routine service</dd>
          <dt>Booking status</dt><dd>Thursday afternoon</dd>
        </dl>
        <div className={styles.previewAction}><Quote size={14} aria-hidden="true" /> Supporting evidence</div>
      </div>
    </div>
  </div>
}

export function CockpitShowcase() {
  return <section className={`${styles.scene} ${styles.cockpit}`} aria-labelledby="cockpit-title">
    <div className={styles.cockpitBackdrop} aria-hidden="true" />
    <svg className={styles.cockpitArcs} viewBox="0 0 1440 420" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="bayline-left-arc" x1="0" x2="1" y1="1" y2="0">
          <stop stopColor="#76DCEB" stopOpacity="0" /><stop offset=".33" stopColor="#76DCEB" /><stop offset="1" stopColor="#76DCEB" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="bayline-right-arc" x1="1" x2="0" y1="1" y2="0">
          <stop stopColor="#76DCEB" stopOpacity="0" /><stop offset=".33" stopColor="#76DCEB" /><stop offset="1" stopColor="#76DCEB" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path pathLength="1" d="M-12 340C66 192 177 85 362 34" stroke="url(#bayline-left-arc)" />
      <path pathLength="1" d="M1452 340C1374 192 1263 85 1078 34" stroke="url(#bayline-right-arc)" />
    </svg>
    <div className={styles.wrap}>
      <header className={styles.centered} data-reveal>
        <div className={styles.showcaseBrand} aria-hidden="true"><img alt="" src="/brand/bayline-horizontal-dark.svg" width="114" height="29" /></div>
        <h2 id="cockpit-title">Powerful intelligence. <em className={styles.gold}>Simple to use.</em></h2>
        <p className={styles.lead}>A clear, everyday workspace for dealership service advisors.</p>
      </header>
      <figure className={styles.cockpitFigure}>
        <CockpitPreview />
        <figcaption className={styles.demoNote}>Illustrative cockpit preview · Sample dealership conversations</figcaption>
      </figure>
    </div>
  </section>
}
