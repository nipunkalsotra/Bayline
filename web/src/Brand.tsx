import { Link } from 'react-router'
import styles from './Brand.module.css'

export function Brand() {
  return <Link className={styles.brand} to="/" aria-label="Bayline home">
    <img className={styles.mark} src="/brand/bayline-monogram.svg" width="25" height="25" alt="" />Bayline
  </Link>
}
