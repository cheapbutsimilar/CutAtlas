import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { AudioLines, BadgeCheck, Check, ChevronDown, CircleAlert, LoaderCircle, X } from 'lucide-react'
import {
  type Config,
  type Dict,
  type Game,
  type Notify,
  type Video,
  fmt,
  subtypes,
  tiers,
  toggle,
  request,
  message,
} from './api'

export function IconButton({
  label,
  children,
  onClick,
  disabled = false,
  active = false,
  className = '',
}: {
  label: string
  children: ReactNode
  onClick: () => void
  disabled?: boolean
  active?: boolean
  className?: string
}) {
  return (
    <button
      className={'iconBtn ' + className + (active ? ' active' : '')}
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  )
}

export function Avatar({ game }: { game: Game }) {
  const [failed, setFailed] = useState(false)
  return (
    <span className="avatar" aria-hidden="true">
      {failed ? game.name[0] : <img src={game.avatar} onError={() => setFailed(true)} alt="" />}
    </span>
  )
}

export function Modal({
  label,
  children,
  close,
  variant = '',
}: {
  label: string
  children: ReactNode
  close: () => void
  variant?: string
}) {
  const frame = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = frame.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={frame}
      className={variant}
      aria-label={label}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      onMouseDown={(e) => {
        if (e.target === frame.current) close()
      }}
    >
      <div className="modalBody">{children}</div>
    </dialog>
  )
}

export function SectionTitle({ title, close, info }: { title: string; close: () => void; info?: string }) {
  return (
    <div className="sectionTitle">
      <div>
        <h2>{title}</h2>
        {info && <p>{info}</p>}
      </div>
      <IconButton label="닫기" onClick={close}>
        <X />
      </IconButton>
    </div>
  )
}

export function Loading({ text = '불러오는 중' }: { text?: string }) {
  return (
    <div className="empty">
      <LoaderCircle className="spin" />
      <span>{text}</span>
    </div>
  )
}

export function Tier({ value }: { value: string }) {
  return (
    <span className={'tier ' + (value === 'official' ? 'verified' : 'curated')} title={tiers[value]}>
      {value === 'official' ? <BadgeCheck size={15} /> : <AudioLines size={14} />}
      {tiers[value]}
    </span>
  )
}

export function Dropdown({
  button,
  children,
  className = '',
}: {
  button: ReactNode
  children: (close: () => void) => ReactNode
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    if (!open) return
    const pos = panel.current!.getBoundingClientRect()
    if (pos.right > window.innerWidth - 12)
      panel.current!.style.left = Math.min(0, window.innerWidth - 12 - pos.right) + 'px'
    const close = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false)
    }
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', key)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', key)
    }
  }, [open])
  return (
    <div ref={box} className={'dropdown ' + className + (open ? ' open' : '')}>
      <button className="trigger" aria-expanded={open} onClick={() => setOpen(!open)}>
        {button}
        <ChevronDown size={14} />
      </button>
      {open && (
        <div ref={panel} className="popup">
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  )
}

export function EditDialog({
  config,
  ids,
  video,
  onClose,
  notify,
  saved,
}: {
  config: Config
  ids: string[]
  video?: Video
  onClose: () => void
  notify: Notify
  saved: () => void
}) {
  const [cat, setCat] = useState(video?.category ?? '')
  const [sub, setSub] = useState(video?.sub_type ?? '')
  const [cast, setCast] = useState(video?.characters.join(', ') ?? '')
  const [version, setVersion] = useState(video?.version ?? '')
  const [tags, setTags] = useState<string[]>(video?.tags ?? [])
  const [tag, setTag] = useState('')
  const [remove, setRemove] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async () => {
    const extra = tag.trim().toLowerCase().replace(/\s+/g, '_')
    const all = Array.from(new Set([...tags, ...(extra ? [extra] : [])]))
    const patch: Dict<unknown> = {}
    if (cat && (!video || cat !== video.category || sub !== video.sub_type)) {
      patch.category = cat
      patch.sub_type = sub
    }
    if (video ? version !== video.version && !!(version || video.version) : version)
      patch.version = version.trim() || null
    const chars = cast
      .split(',')
      .map((n) => n.trim())
      .filter(Boolean)
    if (video ? chars.join() !== video.characters.join() : chars.length)
      patch[video ? 'characters' : 'add_characters'] = chars
    if (video ? all.join() !== video.tags.join() : all.length)
      patch[video ? 'tags' : remove ? 'remove_tags' : 'add_tags'] = all
    if (!Object.keys(patch).length) {
      setError('변경할 항목을 지정하세요.')
      return
    }
    setBusy(true)
    try {
      await request('edit', { ids, patch })
      saved()
      onClose()
      notify(fmt(ids.length) + '개 영상의 분류를 저장했습니다.')
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal label="분류 편집" close={onClose} variant="editModal">
      <SectionTitle
        title={video ? '분류 편집' : fmt(ids.length) + '개 영상 일괄 편집'}
        close={onClose}
        info={video?.title ?? '선택하지 않은 항목은 기존 값을 유지합니다.'}
      />
      <div className="formBody">
        <div className="fieldRow">
          <label>
            카테고리
            <select
              value={cat}
              onChange={(e) => {
                setCat(e.target.value)
                setSub(config.subtypes[e.target.value]?.[0] ?? '')
              }}
            >
              {!video && <option value="">기존 분류 유지</option>}
              {Object.entries(config.categories).map(([key, value]) => (
                <option key={key} value={key}>
                  {value}
                </option>
              ))}
            </select>
          </label>
          <label>
            하위 유형
            <select value={sub} disabled={!cat} onChange={(e) => setSub(e.target.value)}>
              {!cat && <option>유형 유지</option>}
              {config.subtypes[cat]?.map((k) => (
                <option value={k} key={k}>
                  {subtypes[k] ?? k}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="fieldRow">
          <label>
            {video ? '캐릭터' : '추가할 캐릭터'}
            <input value={cast} onChange={(e) => setCast(e.target.value)} placeholder="쉼표로 구분" />
          </label>
          <label>
            버전
            <input
              className="mono"
              value={version}
              onChange={(e) => setVersion(e.target.value)}
              maxLength={32}
              placeholder="예: 2.4"
            />
          </label>
        </div>
        <div className="tagHeading">
          연출 태그{' '}
          {!video && (
            <select value={Number(remove)} onChange={(e) => setRemove(e.target.value === '1')}>
              <option value="0">태그 추가</option>
              <option value="1">태그 제거</option>
            </select>
          )}
        </div>
        <div className="editTags">
          {[...new Set([...Object.keys(config.tags), ...tags])].map((t) => (
            <button
              className={'tagChoice ' + (tags.includes(t) ? 'chosen' : '')}
              key={t}
              title={t}
              onClick={() => setTags(toggle(tags, t))}
            >
              {tags.includes(t) && <Check size={13} />}
              {config.tags[t] ?? t}
            </button>
          ))}
        </div>
        <input
          placeholder="직접 입력 후 Enter"
          value={tag}
          onChange={(e) => setTag(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && tag.trim() && !e.nativeEvent.isComposing) {
              setTags([...new Set([...tags, tag.trim().toLowerCase().replace(/\s+/g, '_')])])
              setTag('')
            }
          }}
        />
        {error && (
          <p className="error">
            <CircleAlert size={15} />
            {error}
          </p>
        )}
      </div>
      <footer className="modalActions">
        <button className="secondary" onClick={onClose}>
          취소
        </button>
        <button className="primary" disabled={busy} onClick={submit}>
          변경 사항 저장
        </button>
      </footer>
    </Modal>
  )
}
