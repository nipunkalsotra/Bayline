import { Link } from 'react-router'
import { CalendarCheck, Inbox, MessageCircleMore, ShieldAlert, Tag } from 'lucide-react'
import { views, type View } from './presentation'
import styles from '../Cockpit.module.css'

const icons = [Inbox, ShieldAlert, MessageCircleMore, CalendarCheck, Tag]
const names = ['Inbox', 'Needs attention', 'Awaiting customer', 'Service bookings', 'Sales opportunities']

export function NavigationRail({ view, onView }: { view: View; onView: (view: View) => void }) {
  return <nav className={styles.rail} aria-label="Workspace navigation">
    <Link className={styles.railBrand} to="/" aria-label="Bayline home" title="Bayline home">
      <img src="/brand/bayline-monogram.svg" width="32" height="32" alt="" />
    </Link>
    <div className={styles.railItems}>
      {views.map((name, index) => {
        const Icon = icons[index]
        return <button className={styles.railButton} type="button" key={name} title={names[index]}
          aria-label={names[index]} aria-pressed={view === name} onClick={() => onView(name)}>
          <Icon size={21} aria-hidden="true" />
        </button>
      })}
    </div>
  </nav>
}
