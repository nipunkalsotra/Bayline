import { ArrowUpRight, ShieldAlert } from 'lucide-react'
import styles from '../Landing.module.css'
import { CockpitLink } from './LandingChrome'

const services = ['Book the right service', 'Surface urgent complaints', 'Discover buying interest']
const principles = [
  'Customer’s words stay visible.',
  'Urgent concerns get attention.',
  'Unclear requests stay with your team.',
]

function EditorialList({ items }: { items: string[] }) {
  return <ol className={styles.editorialList}>
    {items.map((item, index) => <li key={item}><span aria-hidden="true">0{index + 1}</span>{item}</li>)}
  </ol>
}

export function ServiceFloor() {
  return <section id="capabilities" className={`${styles.scene} ${styles.serviceFloor}`} aria-labelledby="floor-title" tabIndex={-1}>
    <div className={`${styles.wrap} ${styles.editorialLayout}`}>
      <figure className={styles.workshopFrame} data-reveal>
        <img src="/landing/service-floor.webp" srcSet="/landing/service-floor-450.webp 450w, /landing/service-floor.webp 635w"
          sizes="(max-width: 760px) 88vw, 42vw" width="635" height="582" loading="lazy" decoding="async"
          alt="A graphite SUV parked beside a lift in a dealership service workshop" />
      </figure>
      <div className={styles.floorCopy} data-reveal>
        <p className={styles.eyebrow}>Designed for the service floor</p>
        <h2 id="floor-title">Less chasing.<br /><span className={styles.gold}>More servicing.</span></h2>
        <p className={styles.lead}>A busy service desk should not have to piece together scattered messages. Bayline helps advisors understand the request and see what needs their attention.</p>
        <div className={styles.cyanRule} aria-hidden="true" />
        <EditorialList items={services} />
      </div>
    </div>
  </section>
}

export function HumanOversight() {
  return <section className={`${styles.scene} ${styles.oversight}`} aria-labelledby="oversight-title">
    <div className={styles.watermark} aria-hidden="true">Control</div>
    <div className={`${styles.wrap} ${styles.editorialLayout}`}>
      <div className={styles.oversightCopy} data-reveal>
        <p className={styles.eyebrow}>Human oversight</p>
        <h2 id="oversight-title">The right call.<br /><span className={styles.gold}>Always <em className={styles.cyan}>yours.</em></span></h2>
        <p className={styles.lead}>When a conversation needs more than automation, Bayline puts the evidence and the next action in your hands.</p>
        <EditorialList items={principles} />
      </div>
      <article className={styles.casePanel} aria-label="Illustrative case review" data-reveal>
        <header className={styles.caseHeader}>
          <p className={styles.eyebrow}>Case review / 01</p>
          <span className={styles.advisorLabel}><span /> Advisor attention</span>
        </header>
        <div className={styles.caseBody}>
          <div className={styles.caseIntro}>
            <span className={styles.sceneIcon}><ShieldAlert size={19} aria-hidden="true" /></span>
            <div><strong>Brake concern</strong><p>Customer conversation · WhatsApp</p></div>
          </div>
          <div className={styles.caseEvidence}>
            <p className={styles.eyebrow}>01 / Original customer message</p>
            <blockquote lang="hi-Latn">“<mark>Brakes bilkul kaam nahi kar rahe.</mark> Please jaldi dekho.”</blockquote>
          </div>
          <div className={styles.caseFinding}>
            <p className={styles.eyebrow}>02 / What Bayline found</p>
            <h3>Needs manager’s attention</h3>
            <p>A reported brake problem needs human review. No automatic reservation.</p>
          </div>
          <div className={styles.caseNext}>
            <div><p className={styles.eyebrow}>03 / Next step</p><strong>Send to manager</strong></div>
            <ArrowUpRight size={18} aria-hidden="true" />
          </div>
        </div>
        <p className={styles.caseFoot}>Illustrative case · No live action</p>
      </article>
    </div>
  </section>
}

export function ClosingCTA() {
  return <section className={`${styles.scene} ${styles.closing}`} aria-labelledby="closing-title">
    <svg className={styles.lightWaves} viewBox="0 0 1440 620" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <path pathLength="1" d="M-120 500C190 475 459 268 875 209c263-38 479-35 687-135" />
      <path pathLength="1" d="M-80 673c362-169 569-158 928-206 382-51 554-181 712-247" />
    </svg>
    <div className={`${styles.wrap} ${styles.centered}`} data-reveal>
      <p className={styles.eyebrow}>Bayline / The service desk, reimagined</p>
      <h2 id="closing-title">Dealership conversations<br /> <span className={styles.gold}>that <em className={styles.cyan}>move forward.</em></span></h2>
      <CockpitLink />
    </div>
  </section>
}
