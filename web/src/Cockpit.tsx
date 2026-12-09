import { useCallback, useEffect, useRef, useState, type ChangeEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleCheck, FileUp, LoaderCircle, X } from 'lucide-react'
import { Brand } from './Brand'
import { Conversation } from './Conversation'
import { Queue, type View } from './Queue'
import { TicketDetails } from './TicketDetails'
import {
  api, ApiError, destinationLabels, formatDuration, stages,
  type CaseDetail, type CaseSummary, type Destination, type Evidence, type Run, type Session,
} from './workspace'
import styles from './Cockpit.module.css'

const sessionKey = 'bayline.workspace'
const runKey = 'bayline.active-run'
const selectionKey = 'bayline.selected-case'

function storedSession(): Session | null {
  try {
    const stored = JSON.parse(sessionStorage.getItem(sessionKey) ?? 'null')
    if (typeof stored?.token === 'string' && typeof stored?.expires_at === 'string') return stored
  } catch {
    // A previous browser session can contain invalid data.
  }
  return null
}

export function Cockpit() {
  const [session, setSession] = useState(storedSession)
  const [requestKey, setRequestKey] = useState(() => crypto.randomUUID())
  const [expired, setExpired] = useState(false)
  const queryClient = useQueryClient()
  const health = useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => api<{ workspace: boolean; mock_tools: boolean }>('/healthz', null, { signal }),
    refetchInterval: 3000,
  })
  const ready = health.isSuccess && health.data.workspace && health.data.mock_tools
  const creation = useQuery({
    queryKey: ['new-workspace', requestKey],
    queryFn: () => api<Session>('/api/workspaces', null, { method: 'POST' }),
    enabled: ready && !session,
    staleTime: Infinity,
    gcTime: 0,
  })

  const expire = useCallback(() => {
    sessionStorage.removeItem(sessionKey)
    sessionStorage.removeItem(runKey)
    sessionStorage.removeItem(selectionKey)
    if (session) queryClient.removeQueries({ queryKey: ['workspace', session.token] })
    setExpired(true)
    setSession(null)
    setRequestKey(crypto.randomUUID())
  }, [queryClient, session])

  useEffect(() => {
    if (session || !creation.data) return
    sessionStorage.removeItem(runKey)
    sessionStorage.removeItem(selectionKey)
    sessionStorage.setItem(sessionKey, JSON.stringify(creation.data))
    setSession(creation.data)
  }, [creation.data, session])

  useEffect(() => {
    if (!session) return
    const timer = setTimeout(expire, Math.max(0, Date.parse(session.expires_at) - Date.now()))
    return () => clearTimeout(timer)
  }, [session, expire])

  return <Workspace key={session?.token ?? 'opening'} session={session} ready={ready}
    healthMessage={health.error?.message} creationError={creation.error?.message}
    retrySession={() => { if (ready) void creation.refetch(); else void health.refetch() }}
    expired={expired} onExpire={expire} />
}

function Workspace({ session, ready, healthMessage, creationError, retrySession, expired, onExpire }: {
  session: Session | null
  ready: boolean
  healthMessage?: string
  creationError?: string
  retrySession: () => void
  expired: boolean
  onExpire: () => void
}) {
  const client = useQueryClient()
  const token = session?.token
  const key = ['workspace', token] as const
  const [selected, setSelected] = useState(() => session ? sessionStorage.getItem(selectionKey) : null)
  const [view, setView] = useState<View>('All')
  const [search, setSearch] = useState('')
  const [mobileThread, setMobileThread] = useState(false)
  const [runId, setRunId] = useState(() => session ? sessionStorage.getItem(runKey) : null)
  const [lastFile, setLastFile] = useState<File>()
  const [notice, setNotice] = useState('')
  const [runError, setRunError] = useState<string>()
  const [highlight, setHighlight] = useState<{ evidence: Evidence } | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const detailsButton = useRef<HTMLButtonElement>(null)
  const detailsDialog = useRef<HTMLDialogElement>(null)
  const restoreDetailsFocus = useRef(true)

  const queue = useQuery({
    queryKey: [...key, 'tickets'],
    queryFn: ({ signal }) => api<{ tickets: CaseSummary[] }>('/api/tickets', token, { signal }),
    enabled: !!token,
  })
  const tickets = queue.data?.tickets ?? []
  const visibleCase = selected ?? tickets[0]?.id
  const detail = useQuery({
    queryKey: [...key, 'ticket', visibleCase],
    queryFn: ({ signal }) => api<CaseDetail>(`/api/tickets/${visibleCase}`, token, { signal }),
    enabled: !!token && !!visibleCase,
  })
  const run = useQuery({
    queryKey: [...key, 'run', runId],
    queryFn: ({ signal }) => api<Run>(`/api/runs/${runId}`, token, { signal }),
    enabled: !!token && !!runId,
    refetchInterval: query => {
      if (query.state.data?.state === 'completed' || query.state.data?.state === 'failed') return false
      if (query.state.error instanceof ApiError && [401, 404].includes(query.state.error.status)) return false
      return query.state.error ? 8000 : 1000
    },
    retry: (count, error) => count < 3 && (!(error instanceof ApiError) || ![401, 404].includes(error.status)),
    retryDelay: (count, error) => Math.max(
      Math.min(1000 * 2 ** count, 8000),
      error instanceof ApiError ? (error.retryAfter ?? 0) * 1000 : 0,
    ),
  })

  const select = useCallback((id: string) => {
    setSelected(id)
    sessionStorage.setItem(selectionKey, id)
    setHighlight(null)
    setMobileThread(true)
  }, [])

  const finish = useCallback((result: Run, duplicate: boolean) => {
    if (result.state === 'failed') {
      setRunError(result.error ?? 'The run ended before the ticket could be saved.')
      return
    }
    if (result.ticket_id) {
      setView('All')
      setSearch('')
      select(result.ticket_id)
      if (result.result) client.setQueryData(['workspace', token, 'ticket', result.ticket_id], result.result)
      void client.invalidateQueries({ queryKey: ['workspace', token, 'tickets'] })
      setNotice(duplicate ? 'Thread already imported. Showing the original case.' : 'Thread processed. Case ready.')
    }
  }, [client, select, token])

  const upload = useMutation({
    mutationFn: (file: File) => api<Run>('/api/threads', token, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: file,
    }),
    onSuccess: result => {
      if (storedSession()?.token !== token) return
      if (result.state === 'completed' || result.state === 'failed') finish(result, true)
      else {
        sessionStorage.setItem(runKey, result.id)
        client.setQueryData([...key, 'run', result.id], result)
        setRunId(result.id)
      }
    },
  })
  const handover = useMutation({
    mutationFn: ({ id, destination }: { id: string; destination: Destination }) => api<CaseDetail>(
      `/api/tickets/${id}/handoffs`, token, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ destination }),
      },
    ),
    onSuccess: (result, { destination }) => {
      if (storedSession()?.token !== token) return
      client.setQueryData([...key, 'ticket', result.id], result)
      void client.invalidateQueries({ queryKey: [...key, 'tickets'] })
      setNotice(destinationLabels[destination])
    },
  })

  const invalidSession = [queue.error, detail.error, run.error, upload.error, handover.error]
    .some(error => error instanceof ApiError && error.status === 401)
  useEffect(() => {
    if (invalidSession) onExpire()
  }, [invalidSession, onExpire])

  useEffect(() => {
    if (!runId) return
    if (run.data?.state === 'completed' || run.data?.state === 'failed') finish(run.data, false)
    else if (run.error instanceof ApiError && run.error.status === 404) setRunError(run.error.message)
    else return
    setRunId(null)
    sessionStorage.removeItem(runKey)
  }, [runId, run.data, run.error, finish])

  const loadedCase = detail.data?.id
  useEffect(() => {
    if (loadedCase && mobileThread && matchMedia('(max-width: 650px)').matches) {
      document.getElementById('conversation-heading')?.focus()
    }
  }, [loadedCase, mobileThread])

  function submit(file: File) {
    setNotice('')
    setRunError(undefined)
    setLastFile(file)
    upload.mutate(file)
  }

  function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0]
    if (file) submit(file)
    event.currentTarget.value = ''
  }

  function backToQueue() {
    setMobileThread(false)
    requestAnimationFrame(() => document.querySelector<HTMLElement>('[data-ticket][aria-current="true"]')?.focus())
  }

  function jump(evidence: Evidence) {
    if (detailsDialog.current?.open) {
      restoreDetailsFocus.current = false
      detailsDialog.current.close()
    }
    setHighlight({ evidence })
  }

  const progress = runId ? run.data : undefined
  const busy = upload.isPending || !!runId
  const canImport = ready && !!session && !busy
  const canRetry = upload.error instanceof ApiError && [0, 429, 503].includes(upload.error.status)
  const openPicker = () => fileInput.current?.click()
  const detailProps = {
    detail: detail.data,
    jump,
    handoff: (destination: Destination) => {
      if (detail.data) {
        setNotice('')
        handover.mutate({ id: detail.data.id, destination })
      }
    },
    pending: handover.isPending,
    error: handover.variables?.id === visibleCase ? handover.error?.message : undefined,
  }

  return <div className={styles.cockpit}>
    <header className={styles.bar}>
      <div className={styles.identity}><Brand /><h1>Advisor cockpit</h1></div>
      <div className={styles.headerActions}>
        {detail.data && <span title={detail.data.source.dealership} className={styles.dealership}>{detail.data.source.dealership}</span>}
        <span className={styles.readiness} role="status">
          <span className={ready && session ? styles.readyDot : styles.waitDot} aria-hidden="true" />
          {ready ? (session ? 'Ready' : 'Opening workspace') : 'Starting backend'}
        </span>
        <input ref={fileInput} type="file" className="sr-only" accept=".json,application/json"
          aria-label="Thread JSON file" tabIndex={-1} onChange={chooseFile} disabled={!canImport} />
        <button type="button" className={styles.importButton} onClick={openPicker} disabled={!canImport}>
          <FileUp size={17} /> Import thread
        </button>
      </div>
    </header>
    <div className={styles.notices}>
      {busy && <div className={styles.progress}>
        <LoaderCircle size={18} className={styles.spinner} aria-hidden="true" />
        <p role="status"><strong>{upload.isPending ? 'Uploading' : progress?.state === 'queued' ? 'Queued' : 'Processing'}</strong>
          <span>{upload.isPending ? 'Checking thread JSON' : progress ? stages[progress.stage] : 'Restoring run status'}</span>
        </p>
        {progress && <span className={styles.elapsed} aria-label={progress.state === 'queued' ? 'Queue wait' : 'Processing elapsed'}>
          {formatDuration((progress.state === 'queued' ? progress.queue_ms : progress.elapsed_ms) ?? 0)}
        </span>}
        {(run.isError || run.failureCount > 0) && <small>Connection interrupted. Retrying run status…</small>}
      </div>}
      {notice && <p className={styles.success} role="status"><CircleCheck size={17} />{notice}</p>}
      {expired && <p className={styles.warning} role="status">Previous workspace session expired. Your new workspace starts empty.</p>}
      {!ready && healthMessage && <div className={styles.warning}>
        <span>{healthMessage}</span><button className={styles.textButton} onClick={retrySession}>Check readiness</button>
      </div>}
      {creationError && !session && <div className={styles.warning} role="alert">
        <span>{creationError}</span><button className={styles.textButton} onClick={retrySession}>Retry workspace</button>
      </div>}
      {(upload.error || runError) && <div className={styles.warning} role="alert">
        <span>{upload.error ? `Import could not finish. ${upload.error.message}` : runError}</span>
        {canRetry && lastFile && <button className={styles.textButton} disabled={!canImport}
          onClick={() => submit(lastFile)}>Retry import</button>}
      </div>}
    </div>
    <main className={`${styles.panes} ${mobileThread ? styles.showThread : ''}`}>
      <Queue tickets={tickets} selected={visibleCase} select={select} view={view} setView={setView}
        search={search} setSearch={setSearch} loading={!!token && queue.isPending}
        error={queue.error?.message} retry={() => void queue.refetch()} />
      <Conversation detail={detail.data} loading={!!visibleCase && detail.isPending} error={detail.error?.message}
        retry={() => void detail.refetch()} highlight={highlight} back={backToQueue} detailsButton={detailsButton}
        details={() => { restoreDetailsFocus.current = true; detailsDialog.current?.showModal() }}
        importThread={canImport && tickets.length === 0 ? openPicker : undefined} />
      <aside className={styles.desktopDetails} aria-label="Ticket details">
        <TicketDetails {...detailProps} />
      </aside>
    </main>
    {detail.data && <dialog ref={detailsDialog} className={styles.drawer} aria-label="Ticket details"
      onClose={() => { if (restoreDetailsFocus.current) detailsButton.current?.focus() }}
      onClick={event => {
        const bounds = event.currentTarget.getBoundingClientRect()
        if (event.target === event.currentTarget && event.clientX < bounds.left) event.currentTarget.close()
      }}>
      <button type="button" className={`${styles.iconButton} ${styles.closeDetails}`} aria-label="Close details"
        onClick={() => detailsDialog.current?.close()}><X size={21} /></button>
      <TicketDetails {...detailProps} />
    </dialog>}
  </div>
}
