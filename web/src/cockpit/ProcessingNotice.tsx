import { CircleCheck, Info, LoaderCircle } from 'lucide-react'
import { formatDuration, stages, type Run } from '../workspace'
import styles from '../Cockpit.module.css'

export function ProcessingNotice({ run, active, interrupted, retry, retrying, notice, error }: {
  run?: Run
  active: boolean
  interrupted: boolean
  retry: () => void
  retrying: boolean
  notice: string
  error?: string
}) {
  if (!active && !notice && !error) return null
  const waiting = run?.state === 'queued'
  const time = run && (waiting ? run.queue_ms : run.elapsed_ms)
  return <div className={styles.processingNotice}>
    {active && <div className={styles.progress}>
      <LoaderCircle size={17} className={styles.spinner} aria-hidden="true" />
      <strong role="status">{run ? stages[run.stage] : 'Restoring import status'}</strong>
      {time != null && <span aria-label={waiting ? 'Queue wait' : 'Processing elapsed'}>{formatDuration(time)}</span>}
      {interrupted && <div role="alert" className={styles.progressRetry}>
        <span>Connection interrupted. Bayline is checking the import again.</span>
        <button type="button" className={styles.textButton} onClick={retry} disabled={retrying}>Check now</button>
      </div>}
    </div>}
    {notice && <div className={styles.success} role="status"><CircleCheck size={17} aria-hidden="true" />{notice}</div>}
    {error && <div className={styles.warning} role="alert"><Info size={17} aria-hidden="true" />{error}</div>}
  </div>
}
