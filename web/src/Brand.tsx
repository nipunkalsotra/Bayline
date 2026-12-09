import { Link } from 'react-router'
import styles from './Brand.module.css'

export function Brand() {
  return <Link className={styles.brand} to="/" aria-label="Bayline home">
    <span className={styles.mark} aria-hidden="true" />Bayline
  </Link>
}
