import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { onlineManager, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { Conversation } from './Conversation'
import { Queue } from './Queue'
import { TicketDetails, type CaseEvidence, type DetailTab } from './TicketDetails'
import { ImportDialog } from './cockpit/ImportDialog'
import { NavigationRail } from './cockpit/NavigationRail'
import { ProcessingNotice } from './cockpit/ProcessingNotice'
import { resolveEvidence, type ResolvedEvidence } from './cockpit/evidence'
import { filterCases, views, type View } from './cockpit/presentation'
import {
  api, ApiError, destinationLabels, friendlyError, type CaseDetail, type CaseSummary,
  type Destination, type Run, type Session,
} from './workspace'
import styles from './Cockpit.module.css'

const sessionKey = 'bayline.workspace'
const runKey = 'bayline.active-run'
const selectionKey = 'bayline.selected-case'
const drawerMedia = '(max-width: 1100px)'
const mobileMedia = '(max-width: 660px)'
const noTickets: CaseSummary[] = []

function viewport() {
  if (matchMedia(mobileMedia).matches) return 'mobile'
  if (matchMedia(drawerMedia).matches) return 'tablet'
  return 'desktop'
}

function subscribeViewport(update: () => void) {
  window.addEventListener('resize', update)
  return () => window.removeEventListener('resize', update)
}

function storedSession(): Session | null {
  try {
    const stored = JSON.parse(sessionStorage.getItem(sessionKey) ?? 'null')
    if (typeof stored?.token === 'string' && stored.token && Number.isFinite(Date.parse(stored.expires_at))) return stored
  } catch {
    return null
  }
  return null
}

function sessionStorageClear() {
  sessionStorage.removeItem(sessionKey)
  sessionStorage.removeItem(runKey)
  sessionStorage.removeItem(selectionKey)
}

function sessionIsCurrent(token: string | undefined) {
  const current = storedSession()
  return current?.token === token && !!current && Date.parse(current.expires_at) > Date.now()
}

function authRetry(count: number, error: Error) {
  return count < 3 && (!(error instanceof ApiError) || ![401, 404].includes(error.status))
}

function retryDelay(count: number, error: Error | null) {
  const advisory = error instanceof ApiError ? (error.retryAfter ?? 0) * 1000 : 0
  return Math.max(advisory, Math.min(1000 * 2 ** count, 8000))
}

export function Cockpit() {
  const [session, setSession] = useState(() => {
    const saved = storedSession()
    return saved && Date.parse(saved.expires_at) > Date.now() ? saved : null
  })
  const [requestKey, setRequestKey] = useState(() => crypto.randomUUID())
  const [expired, setExpired] = useState(() => !session && !!storedSession())
  const queryClient = useQueryClient()
  const online = useSyncExternalStore(onlineManager.subscribe, () => onlineManager.isOnline())
  const health = useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => api<{ workspace: boolean; mock_tools: boolean }>('/healthz', null, { signal }),
    refetchInterval: query => query.state.error ? retryDelay(2, query.state.error) : query.state.data ? 30_000 : 3000,
  })
  const ready = online && health.isSuccess && health.data.workspace && health.data.mock_tools
  const creation = useQuery({
    queryKey: ['new-workspace', requestKey],
    queryFn: () => api<Session>('/api/workspaces', null, { method: 'POST' }),
    enabled: ready && !session,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })

  const expire = useCallback(() => {
    sessionStorageClear()
    if (session) queryClient.removeQueries({ queryKey: ['workspace', session.token] })
    setExpired(true)
    setSession(null)
    setRequestKey(crypto.randomUUID())
  }, [queryClient, session])

  useEffect(() => {
    if (session || !creation.data) return
    sessionStorageClear()
    sessionStorage.setItem(sessionKey, JSON.stringify(creation.data))
    setSession(creation.data)
  }, [creation.data, session])

  useEffect(() => {
    if (!session) return
    const timer = setTimeout(expire, Math.max(0, Date.parse(session.expires_at) - Date.now()))
    const onReturn = () => {
      if (Date.parse(session.expires_at) <= Date.now()) expire()
    }
    document.addEventListener('visibilitychange', onReturn)
    return () => {
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', onReturn)
    }
  }, [session, expire])

  let connection = 'Starting service'
  if (ready) connection = session ? 'Ready' : creation.isError ? 'Service unavailable' : 'Opening workspace'
  else if (health.error instanceof ApiError) {
    if (health.error.starting) connection = 'Starting service'
    else connection = health.error.status === 0 && session ? 'Connection interrupted' : 'Service unavailable'
  } else if (health.isSuccess) connection = 'Service unavailable'
  if (!online) connection = 'Connection interrupted'

  return <Workspace key={session?.token ?? 'opening'} session={session} ready={ready}
    connection={connection} online={online} connectionError={creation.isError ? 'Could not open the workspace.' : undefined}
    canReconnect={online && (health.isError || creation.isError || (health.isSuccess && !ready))}
    reconnecting={health.isFetching || creation.isFetching}
    retrySession={() => { if (ready && !session) void creation.refetch(); else void health.refetch() }}
    expired={expired} onExpire={expire} />
}

function Workspace({ session, ready, connection, connectionError, canReconnect, reconnecting, retrySession, expired, onExpire, online }: {
  session: Session | null
  ready: boolean
  connection: string
  online: boolean
  connectionError?: string
  canReconnect: boolean
  reconnecting: boolean
  retrySession: () => void
  expired: boolean
  onExpire: () => void
}) {
  const client = useQueryClient()
  const screen = useSyncExternalStore(subscribeViewport, viewport)
  const token = session?.token
  const key = ['workspace', token] as const
  const [selected, setSelected] = useState(() => token ? sessionStorage.getItem(selectionKey) : null)
  const [view, setView] = useState<View>(views[0])
  const [search, setSearch] = useState('')
  const [mobileThread, setMobileThread] = useState(() => !!selected)
  const [runId, setRunId] = useState(() => token ? sessionStorage.getItem(runKey) : null)
  const [notice, setNotice] = useState('')
  const [runError, setRunError] = useState<string>()
  const [importWait, setImportWait] = useState<number>()
  const [highlight, setHighlight] = useState<{ id: string; span: ResolvedEvidence } | null>(null)
  const [panel, setPanel] = useState<{ id: string | undefined; tab: DetailTab }>()
  const uploadLock = useRef(false)
  const handoffLock = useRef(false)
  const detailsButton = useRef<HTMLButtonElement>(null)
  const desktopTab = useRef<HTMLButtonElement>(null)
  const drawerTab = useRef<HTMLButtonElement>(null)
  const detailsDialog = useRef<HTMLDialogElement>(null)
  const importDialog = useRef<HTMLDialogElement>(null)
  const detailsInvoker = useRef<HTMLElement | null>(null)
  const restoreDetailsFocus = useRef(true)

  const queue = useQuery({
    queryKey: [...key, 'tickets'],
    queryFn: ({ signal }) => api<{ tickets: CaseSummary[] }>('/api/tickets', token, { signal }),
    enabled: !!token,
  })
  const tickets = queue.data?.tickets ?? noTickets
  const items = useMemo(() => filterCases(tickets, view, search), [tickets, view, search])
  // A filtered-out selection remains available when returning to its view.
  const visibleCase = items.some(item => item.id === selected) ? selected! : items[0]?.id
  const tab = panel?.id === visibleCase ? panel?.tab ?? 'Details' : 'Details'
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
      return query.state.error ? retryDelay(3, query.state.error) : 1000
    },
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: authRetry,
    retryDelay,
  })

  const select = useCallback((id: string) => {
    setSelected(id)
    sessionStorage.setItem(selectionKey, id)
    setHighlight(null)
    setPanel({ id, tab: 'Details' })
    setMobileThread(true)
  }, [])

  const finish = useCallback((result: Run, duplicate: boolean) => {
    if (!sessionIsCurrent(token)) return
    if (result.state === 'failed') {
      setRunError('Processing stopped before a result was saved. Check the service ticket outcome before taking further action.')
      return
    }
    if (result.ticket_id) {
      setView(views[0])
      setSearch('')
      select(result.ticket_id)
      void client.invalidateQueries({ queryKey: ['workspace', token, 'tickets'] })
      setNotice(duplicate ? 'This conversation was already imported.' : 'Conversation processed. Your case is ready.')
    }
  }, [client, select, token])

  const upload = useMutation({
    networkMode: 'always',
    mutationFn: (file: File) => api<Run>('/api/threads', token, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: file,
    }),
    onError: error => {
      if (error instanceof ApiError && error.retryAfter) setImportWait(error.retryAfter * 1000)
    },
    onSuccess: result => {
      if (!sessionIsCurrent(token)) return
      importDialog.current?.close()
      if (result.state === 'completed' || result.state === 'failed') finish(result, true)
      else {
        sessionStorage.setItem(runKey, result.id)
        client.setQueryData([...key, 'run', result.id], result)
        setRunId(result.id)
      }
    },
    onSettled: () => { uploadLock.current = false },
  })
  const handover = useMutation({
    networkMode: 'always',
    mutationFn: ({ id, destination }: { id: string; destination: Destination }) => api<CaseDetail>(
      `/api/tickets/${id}/handoffs`, token, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ destination }),
      },
    ),
    onSuccess: async (result, { destination }) => {
      await client.cancelQueries({ queryKey: [...key, 'ticket', result.id] })
      if (!sessionIsCurrent(token)) return
      client.setQueryData([...key, 'ticket', result.id], result)
      client.setQueryData<{ tickets: CaseSummary[] }>([...key, 'tickets'], current => current && ({
        tickets: current.tickets.map(item => item.id === result.id ? {
          ...item, needs_review: result.needs_review, manager_handoff: result.manager_handoff,
          sales_handoff: result.sales_handoff,
        } : item),
      }))
      void client.invalidateQueries({ queryKey: [...key, 'tickets'] })
      setNotice(destinationLabels[destination])
    },
    onSettled: () => { handoffLock.current = false },
  })

  const invalidSession = [queue.error, detail.error, run.error, upload.error, handover.error]
    .some(error => error instanceof ApiError && error.status === 401)
  useEffect(() => {
    if (invalidSession) onExpire()
  }, [invalidSession, onExpire])

  useEffect(() => {
    if (!runId) return
    if (run.data?.state === 'completed' || run.data?.state === 'failed') finish(run.data, false)
    else if (run.error instanceof ApiError && run.error.status === 404) {
      setRunError('This import could not be found. Check the inbox before importing the same file again.')
    } else return
    setRunId(null)
    if (sessionIsCurrent(token)) sessionStorage.removeItem(runKey)
  }, [runId, run.data, run.error, finish, token])

  useEffect(() => {
    if (!importWait) return
    const timer = setTimeout(() => setImportWait(undefined), importWait)
    return () => clearTimeout(timer)
  }, [importWait])

  const loadedCase = detail.data?.id
  useEffect(() => {
    if (loadedCase && mobileThread && matchMedia(mobileMedia).matches) {
      document.getElementById('conversation-heading')?.focus()
    }
  }, [loadedCase, mobileThread])

  const evidence = useMemo(() => {
    const result: CaseEvidence = {
      requested_slot: [], escalation: [], sales_lead: [], missing: new Set(),
    }
    if (!detail.data) return result
    const { evidence, source, verified_lead, ticket } = detail.data
    for (const item of evidence) {
      const span = resolveEvidence(item, source.messages)
      if (!span) result.missing.add(item.field)
      else if (item.field !== 'sales_lead' || (verified_lead && ticket.sales_lead.is_lead)) {
        const field = result[item.field]
        if (!field.some(saved => saved.position === span.position && saved.start === span.start && saved.end === span.end)) {
          field.push(span)
        }
      }
    }
    return result
  }, [detail.data])

  function setFilter(next: View) {
    setView(next)
    setMobileThread(false)
    setHighlight(null)
  }

  function setFilterFromRail(next: View) {
    setFilter(next)
    if (matchMedia(mobileMedia).matches) requestAnimationFrame(() => document.getElementById('queue-heading')?.focus())
  }

  function backToQueue() {
    setMobileThread(false)
    requestAnimationFrame(() => (document.querySelector<HTMLElement>('[data-ticket][aria-current="true"]')
      ?? document.getElementById('queue-heading'))?.focus())
  }

  function openDetails() {
    setPanel({ id: visibleCase, tab: 'Details' })
    detailsInvoker.current = document.activeElement instanceof HTMLElement ? document.activeElement : detailsButton.current
    if (screen !== 'desktop') {
      restoreDetailsFocus.current = true
      detailsDialog.current?.showModal()
      drawerTab.current?.focus()
    } else {
      desktopTab.current?.focus()
    }
  }

  function jump(span: ResolvedEvidence) {
    if (detailsDialog.current?.open) {
      restoreDetailsFocus.current = false
      detailsDialog.current.close()
    }
    if (detail.data) setHighlight({ id: detail.data.id, span: { ...span } })
  }

  const canImport = ready && !!token && !runId && !upload.isPending && !invalidSession
  function openImport() {
    upload.reset()
    importDialog.current?.showModal()
    importDialog.current?.querySelector<HTMLElement>('[data-file-picker]')?.focus()
  }

  function submit(file: File) {
    if (!canImport || uploadLock.current) return
    uploadLock.current = true
    setNotice('')
    setRunError(undefined)
    upload.mutate(file)
  }

  const activeDetail = invalidSession ? undefined : detail.data
  const activeSpan = highlight && highlight.id === activeDetail?.id && evidence[highlight.span.field].some(
    span => span.position === highlight.span.position && span.start === highlight.span.start &&
      span.end === highlight.span.end && span.quote === highlight.span.quote,
  ) ? highlight.span : null
  const detailProps = {
    detail: activeDetail,
    evidence,
    tab,
    setTab: (next: DetailTab) => setPanel({ id: visibleCase, tab: next }),
    jump,
    handoff: (destination: Destination) => {
      if (!activeDetail || handoffLock.current) return
      if (destination === 'manager' ? activeDetail.manager_handoff :
        activeDetail.sales_handoff || !evidence.sales_lead.length) return
      handoffLock.current = true
      setNotice('')
      handover.mutate({ id: activeDetail.id, destination })
    },
    pending: handover.isPending ? handover.variables.destination : undefined,
    error: handover.variables?.id === visibleCase ? handover.error : null,
  }

  const notices = <ProcessingNotice run={runId ? run.data : undefined} active={!!runId}
    interrupted={!online || run.isError || run.failureCount > 0} retry={() => void run.refetch()}
    retrying={!online || run.isFetching || (run.error instanceof ApiError &&
      Date.now() - run.errorUpdatedAt < (run.error.retryAfter ?? 0) * 1000)}
    notice={notice} error={runError} />
  const inboxError = queue.error ? friendlyError(queue.error, 'The inbox could not be loaded.') : undefined
  const detailError = detail.error ? friendlyError(detail.error, detail.error instanceof ApiError && detail.error.status === 404
    ? 'This conversation is no longer available in the workspace.' : 'The conversation could not be loaded.') : undefined
  const showThread = mobileThread && !!visibleCase && !invalidSession
  const mobileInbox = screen === 'mobile' && !showThread

  return <div className={`${styles.cockpit} ${showThread ? styles.showThread : ''}`}>
    <NavigationRail view={view} onView={setFilterFromRail} />
    <div className={styles.inboxPane} role={mobileInbox ? 'main' : undefined}>
      <Queue tickets={invalidSession ? noTickets : tickets} items={invalidSession ? noTickets : items}
        selected={visibleCase} select={select} view={view} setView={setFilter}
        search={search} setSearch={value => { setSearch(value); setHighlight(null) }}
        loading={!!token && queue.isPending} error={inboxError} retry={() => void queue.refetch()}
        canImport={canImport} openImport={openImport} connectionReady={ready && !!session}
        connection={<>
          <span>{connection}</span>
          {canReconnect && <button className={styles.textButton} type="button" disabled={reconnecting}
            onClick={retrySession}>{connectionError ? 'Retry workspace' : 'Check connection'}</button>}
          {connectionError && <span className="sr-only">{connectionError}</span>}
          {expired && <span className={styles.expired}>Previous workspace session expired. Your new workspace starts empty.</span>}
        </>} />
      {mobileInbox && notices}
    </div>
    <Conversation detail={activeDetail} loading={!!visibleCase && detail.isPending} error={detailError}
      retry={() => void detail.refetch()} highlight={activeSpan}
      clearHighlight={() => setHighlight(null)} back={backToQueue} detailsButton={detailsButton}
      details={openDetails} importChat={canImport ? openImport : undefined}
      opening={!session || queue.isPending} filtered={!!tickets.length || view !== views[0] || !!search.trim()}
      hasSalesEvidence={!!evidence.sales_lead.length} notices={mobileInbox ? null : notices} />
    {screen === 'desktop' && <aside className={styles.desktopDetails} aria-label="Ticket details">
      <TicketDetails {...detailProps} tabButton={desktopTab} />
    </aside>}
    {screen !== 'desktop' && activeDetail && <dialog ref={detailsDialog} className={styles.drawer} aria-labelledby="drawer-title"
      onClose={() => {
        if (restoreDetailsFocus.current) (detailsInvoker.current ?? detailsButton.current)?.focus()
      }}
      onClick={event => {
        if (event.target === event.currentTarget && event.clientX < event.currentTarget.getBoundingClientRect().left) {
          event.currentTarget.close()
        }
      }}>
      <header className={styles.drawerHeader}>
        <h2 id="drawer-title">Ticket details</h2>
        <button type="button" className={styles.iconButton} aria-label="Close details"
          onClick={() => detailsDialog.current?.close()}><X size={20} aria-hidden="true" /></button>
      </header>
      <TicketDetails {...detailProps} tabButton={drawerTab} />
    </dialog>}
    <ImportDialog dialog={importDialog} pending={upload.isPending} error={upload.error}
      available={canImport} retrying={!!importWait} reset={upload.reset} submit={submit} />
  </div>
}
