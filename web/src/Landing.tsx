import { ArrowRight, CalendarDays, CarFront, TriangleAlert } from 'lucide-react'
import { Link } from 'react-router'
import { Brand } from './Brand'
import styles from './Landing.module.css'

const outcomes = [
  { icon: CalendarDays, title: 'Book the right slot', text: 'Confirm the date and time the customer actually requested.' },
  { icon: TriangleAlert, title: 'Escalate urgent cases', text: 'Give managers the original conversation and the words that triggered review.' },
  { icon: CarFront, title: 'Surface sales leads', text: 'Catch exchange and buying interest inside everyday service chats.' },
]

export function Landing() {
  return <div className={styles.landing}>
    <header className={styles.header}>
      <nav className={styles.nav} aria-label="Main navigation">
        <Brand />
        <div className={styles.links}>
          <a href="#how-it-works">How it works</a>
          <Link className={styles.cta} to="/app">Open cockpit <ArrowRight size={15} /></Link>
        </div>
      </nav>
    </header>
    <main>
      <section className={styles.hero} aria-labelledby="headline">
        <div className={styles.copy}>
          <h1 id="headline">Every service conversation, <span>accounted for.</span></h1>
          <p>Turn dealership messages into bookings, handoffs and sales leads.</p>
          <Link className={styles.cta} to="/app">Open advisor cockpit <ArrowRight size={19} /></Link>
        </div>
        <figure className={styles.figure}>
          <img src="/workshop.webp" srcSet="/workshop-768.webp 768w, /workshop.webp 1440w"
            sizes="(max-width: 850px) 91vw, (max-width: 1520px) 54vw, 820px"
            width="1440" height="960" fetchPriority="high"
            alt="A graphite SUV parked in a sunlit dealership service bay" />
          <figcaption className={styles.example}>
            <span className={styles.exampleLabel}>Example workflow</span>
            <p className={styles.exampleQuote}>“Thursday dopahar kar do.”</p>
            <div className={styles.exampleResult}>
              <strong>Service booked</strong>
              <span>Thursday · Afternoon</span>
              <span className={styles.exampleLead}>Exchange lead captured</span>
            </div>
          </figcaption>
        </figure>
      </section>
      <section id="how-it-works" className={styles.how} aria-labelledby="how-heading">
        <div className={styles.outcomes}>
          <h2 id="how-heading">From message<br /> to next action</h2>
          {outcomes.map(({ icon: Icon, title, text }) => <article key={title}>
            <Icon size={29} strokeWidth={1.6} aria-hidden="true" />
            <h3>{title}</h3>
            <p>{text}</p>
          </article>)}
        </div>
      </section>
    </main>
  </div>
}
