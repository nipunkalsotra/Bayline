import { useRef, useState, type RefObject } from 'react'
import { FileJson, Upload, X } from 'lucide-react'
import { ApiError, friendlyError } from '../workspace'
import styles from '../Cockpit.module.css'

const limit = 128 * 1024
const threadKeys = ['thread_id', 'dealership', 'now', 'messages'] as const
const messageKeys = ['id', 'channel', 'sender', 'phone', 'ts', 'type', 'text'] as const

function hasKeys<K extends string>(value: unknown, keys: readonly K[]): value is Record<K, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key))
}

function dateTime(value: unknown) {
  return typeof value === 'string' && /T.*(?:Z|[+-]\d{2}:\d{2})$/i.test(value) && Number.isFinite(Date.parse(value))
}

function validThread(value: unknown) {
  return hasKeys(value, threadKeys) && typeof value.thread_id === 'string' &&
    typeof value.dealership === 'string' && dateTime(value.now) && Array.isArray(value.messages) &&
    value.messages.length > 0 && value.messages.every(message => hasKeys(message, messageKeys) &&
      messageKeys.every(key => typeof message[key] === 'string') && dateTime(message.ts) &&
      (message.sender === 'customer' || message.sender === 'dealer') &&
      (message.channel === 'whatsapp' || message.channel === 'sms') &&
      (message.type === 'text' || message.type === 'forwarded' || message.type === 'voice_note_transcript'))
}

async function fileError(file: File) {
  if (!/\.json$/i.test(file.name)) return 'Choose a .json conversation file.'
  if (!file.size) return 'This file is empty. Choose a conversation with at least one message.'
  if (file.size > limit) return 'This file is larger than 128 KiB. Choose a smaller JSON file.'
  let text: string
  try {
    text = await file.text()
  } catch {
    return 'The file could not be read. Choose it again.'
  }
  let data: unknown
  try {
    data = JSON.parse(text)
  } catch {
    return 'This file contains invalid JSON. Check the file and try again.'
  }
  if (!validThread(data)) return 'The file does not match the Trackaroo conversation format. Check the thread and message fields.'
}

function uploadError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 409) return 'This conversation ID is already in the workspace with different content. Check the file before importing.'
    if (error.status === 422) return 'The service could not read a valid Trackaroo conversation. Check the file and try again.'
  }
  return friendlyError(error, 'The conversation could not be imported. Check the file and try again.')
}

export function ImportDialog({ dialog, available, pending, retrying, error, reset, submit }: {
  dialog: RefObject<HTMLDialogElement | null>
  available: boolean
  pending: boolean
  retrying: boolean
  error: Error | null
  reset: () => void
  submit: (file: File) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const generation = useRef(0)
  const dragDepth = useRef(0)
  const [file, setFile] = useState<File>()
  const [validation, setValidation] = useState<string>()
  const [checking, setChecking] = useState(false)
  const [dragging, setDragging] = useState(false)

  async function select(files: FileList | null) {
    if (!files?.length || pending) return
    const current = ++generation.current
    reset()
    setFile(files[0])
    setValidation(undefined)
    setChecking(true)
    const issue = files.length === 1 ? await fileError(files[0]) : 'Choose one conversation file at a time.'
    if (generation.current !== current) return
    setValidation(issue)
    setChecking(false)
  }

  function clear() {
    ++generation.current
    dragDepth.current = 0
    setFile(undefined)
    setValidation(undefined)
    setChecking(false)
    setDragging(false)
  }

  return <dialog ref={dialog} className={styles.importDialog} aria-labelledby="import-title"
    aria-describedby="import-description" onClose={clear}
    onCancel={event => { if (pending) event.preventDefault() }}>
    <form onSubmit={event => {
      event.preventDefault()
      if (file && !checking && !validation && available && !pending && !retrying) submit(file)
    }}>
      <header className={styles.dialogHeader}>
        <span className={styles.placeholderIcon}><Upload size={21} aria-hidden="true" /></span>
        <button type="button" className={styles.iconButton} aria-label="Close import" disabled={pending}
          onClick={() => dialog.current?.close()}><X size={20} aria-hidden="true" /></button>
      </header>
      <h2 id="import-title">Import customer conversation</h2>
      <p id="import-description">Choose a conversation file to prepare a service ticket.</p>
      <div className={styles.dropZone} data-dragging={dragging}
        onDragEnter={event => {
          event.preventDefault()
          if (!pending && ++dragDepth.current === 1) setDragging(true)
        }}
        onDragOver={event => { event.preventDefault(); event.dataTransfer.dropEffect = pending ? 'none' : 'copy' }}
        onDragLeave={event => {
          event.preventDefault()
          dragDepth.current = Math.max(0, dragDepth.current - 1)
          if (dragDepth.current === 0) setDragging(false)
        }}
        onDrop={event => {
          event.preventDefault()
          dragDepth.current = 0
          setDragging(false)
          void select(event.dataTransfer.files)
        }}>
        <FileJson size={25} aria-hidden="true" />
        <strong>{file ? file.name : 'Drag a conversation file here'}</strong>
        {file && <span>{file.size.toLocaleString('en-IN')} bytes</span>}
        <input ref={input} type="file" hidden accept=".json,application/json"
          aria-label="Conversation JSON file" onChange={event => {
            void select(event.currentTarget.files)
            event.currentTarget.value = ''
          }} />
        <button data-file-picker type="button" className={styles.outlineButton} disabled={pending}
          onClick={() => input.current?.click()}>{file ? 'Choose another file' : 'Choose file'}</button>
      </div>
      <p className={styles.formatHint}>Trackaroo JSON up to 128 KiB. Supports text, forwarded messages, and supplied voice-note transcripts.</p>
      {(validation || error) && <p className={styles.actionError} role="alert">{validation || uploadError(error)}</p>}
      {retrying && <p role="status">Waiting before retrying is available.</p>}
      {checking && <p role="status">Checking file…</p>}
      <footer className={styles.dialogActions}>
        <button type="button" className={styles.outlineButton} disabled={pending} onClick={() => dialog.current?.close()}>Cancel</button>
        <button type="submit" className={styles.primaryButton}
          disabled={!file || checking || !!validation || !available || pending || retrying}>
          {pending ? 'Importing…' : error ? 'Retry import' : 'Import conversation'}
        </button>
      </footer>
    </form>
  </dialog>
}
