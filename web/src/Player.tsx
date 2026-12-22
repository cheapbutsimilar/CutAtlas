import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import {
  ArrowDownToLine,
  Bookmark,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Download,
  ExternalLink,
  FileJson,
  Film,
  Image as ImageIcon,
  Link2,
  LoaderCircle,
  Maximize,
  Pause,
  PanelRightClose,
  PanelRightOpen,
  Pencil,
  Play,
  Repeat2,
  ScanLine,
  Scissors,
  SkipBack,
  SkipForward,
  SquareArrowOutUpRight,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react'
import {
  type Config,
  type Detail,
  type Job,
  type Manifest,
  type Mark,
  type Notify,
  type Queue,
  message,
  poster,
  regions,
  request,
  shotImage,
  STATIC_MODE,
  subtypes,
  time,
} from './api'
import { Avatar, EditDialog, IconButton, Loading, Modal, Tier } from './ui'
import { PaletteBar } from './Gallery'

type Tab = 'info' | 'marks' | 'clips'
// Allow for floating-point subtraction at the 40 ms boundary, as in archiver/media.py.
const validRange = (start: number, end: number) => end - start >= 0.04 - 1e-9
type PlayerProps = {
  fromShot: boolean
  id: string
  config: Config
  queue: Queue
  notify: Notify
  refresh: () => void
  close: () => void
  move: (delta: number) => void
  hasPrev: boolean
  hasNext: boolean
  initialTab: Tab
}

function TimeInput({
  label,
  value,
  set,
  now,
}: {
  label: string
  value: number
  set: (v: number) => void
  now: () => number
}) {
  const [text, setText] = useState(time(value, true))
  useEffect(() => setText(time(value, true)), [value])
  const commit = () => {
    const parts = text.trim().split(':')
    let total = 0
    if (
      parts.length > 3 ||
      parts.some(
        (n, i) =>
          !/^(\d+\.?\d*|\.\d+)$/.test(n) ||
          (i > 0 && Number(n) >= 60) ||
          (i < parts.length - 1 && !/^\d+$/.test(n))
      )
    ) {
      setText(time(value, true))
      return
    }
    parts.forEach((n) => {
      total = total * 60 + Number(n)
    })
    if (Number.isFinite(total)) set(total)
    setText(time(value, true))
  }
  return (
    <div className="timeBox">
      <button title={'현재 위치를 ' + label + '으로 설정'} onClick={() => set(now())}>
        {label}
      </button>
      <input
        aria-label={label + ' 시간'}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) e.currentTarget.blur()
        }}
      />
    </div>
  )
}

function BookmarkRow({
  mark,
  local,
  seek,
  sync,
  notify,
}: {
  mark: Mark
  local: boolean
  seek: (s: number) => void
  sync: () => void
  notify: Notify
}) {
  const [note, setNote] = useState(mark.note)
  const [confirm, setConfirm] = useState(false)
  const save = async () => {
    if (note === mark.note) return
    try {
      await request('bookmarks/' + mark.id, { note }, 'PATCH')
      sync()
    } catch (e) {
      notify(message(e), true)
    }
  }
  const remove = async () => {
    if (!confirm) {
      setConfirm(true)
      return
    }
    try {
      await request('bookmarks/' + mark.id, undefined, 'DELETE')
      sync()
    } catch (e) {
      notify(message(e), true)
    }
  }
  return (
    <div className="mark">
      <div>
        <button className="stamp" onClick={() => seek(mark.seconds)} disabled={!local}>
          <Bookmark size={14} />
          {local ? time(mark.seconds, true) : '영상 북마크'}
        </button>
        <button
          className="textBtn"
          aria-label={confirm ? '삭제 확인' : '북마크 삭제'}
          onClick={remove}
          onBlur={() => setConfirm(false)}
        >
          {confirm ? '삭제 확인' : <Trash2 size={14} />}
        </button>
      </div>
      <input
        placeholder="메모 입력"
        value={note}
        maxLength={300}
        onBlur={save}
        onChange={(e) => setNote(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) e.currentTarget.blur()
        }}
      />
    </div>
  )
}

function stripKey(t: number, shots: Manifest['shots']) {
  return shots.findLast((s) => s.time_sec <= t + 0.00001)?.index
}

type Palettes = { scan_id?: string; palettes: Record<number, string[]> }
function CurrentPalette({ id, scan, index }: { id: string; scan?: string; index: number }) {
  const [data, setData] = useState<Palettes>()
  const [failed, setFailed] = useState(false)
  const [notice, setNotice] = useState('')
  const batch = Math.floor((index - 1) / 32) * 32
  useEffect(() => {
    const ctrl = new AbortController()
    setFailed(false)
    request<Palettes>(
      'videos/' + id + '/palettes?offset=' + batch + '&limit=32',
      undefined,
      'GET',
      ctrl.signal
    )
      .then((r) => {
        if (!ctrl.signal.aborted) {
          setData(r)
          if (r.scan_id !== scan) setFailed(true)
        }
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setFailed(true)
      })
    return () => ctrl.abort()
  }, [id, scan, batch])
  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 1900)
    return () => clearTimeout(timer)
  }, [notice])
  const colors = data?.scan_id === scan ? data?.palettes[index] : undefined
  return (
    <div className="currentPalette" data-shot={index} title={index + '번 샷 키프레임의 대표 색상'}>
      {colors?.length ? (
        <PaletteBar colors={colors} notify={setNotice} />
      ) : (
        <span className="paletteEmpty">
          {failed || colors ? '이 샷의 색상 정보가 없습니다.' : '색상 분석 중'}
        </span>
      )}
      {notice && (
        <span className="copied" role="status">
          {notice}
        </span>
      )}
    </div>
  )
}

function ShotStrip({
  base,
  id,
  manifest,
  current,
  seek,
  changePage,
  busy,
  analyze,
}: {
  base: string
  id: string
  manifest: Manifest | null
  current: number
  seek: (v: number) => void
  changePage: (step: number) => void
  busy: boolean
  analyze: () => void
}) {
  const row = useRef<HTMLDivElement>(null)
  const focus = stripKey(current, manifest?.shots ?? [])
  useEffect(() => {
    const el = row.current?.querySelector<HTMLElement>('.currentShot')
    if (el && row.current) {
      const x = el.offsetLeft - row.current.scrollLeft
      if (x < 0 || x + el.offsetWidth > row.current.clientWidth)
        row.current.scrollTo({ left: el.offsetLeft - 8, behavior: 'smooth' })
    }
  }, [focus])
  return (
    <section className="shots">
      {focus !== undefined && <CurrentPalette id={id} scan={manifest?.scan_id} index={focus} />}
      <div className="shotHeading">
        <strong>
          <Film size={15} />샷 탐색 <span>{manifest?.total ? fmtShot(focus, manifest.total) : 0}</span>
        </strong>
        <div>
          {!!manifest?.sheets.length && (
            <>
              <a className="textBtn" href={base + '/shots/shots.json?save=true'} title="타임스탬프 JSON">
                <FileJson size={15} />
                타임스탬프
              </a>
              {manifest.sheets.length === 1 ? (
                <a
                  className="textBtn"
                  href={base + '/shots/' + manifest.sheets[0]}
                  target="_blank"
                  rel="noreferrer"
                >
                  <ImageIcon size={15} />
                  콘택트 시트
                </a>
              ) : (
                <select
                  aria-label="콘택트 시트 열기"
                  value=""
                  onChange={(e) => window.open(base + '/shots/' + e.target.value, '_blank', 'noopener')}
                >
                  <option value="" disabled>
                    콘택트 시트
                  </option>
                  {manifest.sheets.map((file, i) => (
                    <option key={file} value={file}>
                      {i * 25 + 1}–{Math.min((i + 1) * 25, manifest.total)}컷
                    </option>
                  ))}
                </select>
              )}
            </>
          )}
          <IconButton label="샷 분석" disabled={busy} onClick={analyze}>
            <ScanLine size={16} />
          </IconButton>
        </div>
      </div>
      {manifest?.total ? (
        <div
          className="shotStrip"
          ref={row}
          onWheel={(e) => {
            if (row.current && Math.abs(e.deltaY) > Math.abs(e.deltaX)) row.current.scrollLeft += e.deltaY
          }}
        >
          {manifest.offset > 0 && (
            <button className="textBtn" onClick={() => changePage(-1)}>
              이전 샷
            </button>
          )}
          {manifest.shots.map((s) => (
            <button
              key={s.index}
              className={s.index === focus ? 'currentShot' : ''}
              onClick={() => seek(s.time_sec)}
              title={
                s.index +
                '번 샷 · ' +
                time(s.time_sec, true) +
                (s.scene_score == null ? '' : ' · 전환 점수 ' + s.scene_score.toFixed(3))
              }
            >
              <img loading="lazy" src={shotImage(id, s, manifest.scan_id)} alt={s.index + '번 샷'} />
              <span>{time(s.time_sec, true)}</span>
            </button>
          ))}
          {manifest.total > manifest.offset + manifest.shots.length && (
            <button className="textBtn" onClick={() => changePage(1)}>
              다음 샷
            </button>
          )}
        </div>
      ) : (
        <button className="secondary" onClick={analyze} disabled={busy}>
          <ScanLine size={16} />샷 분석 시작
        </button>
      )}
    </section>
  )
}

function fmtShot(index: number | undefined, total: number) {
  return index
    ? index.toLocaleString('ko-KR') + ' / ' + total.toLocaleString('ko-KR')
    : total.toLocaleString('ko-KR')
}

function Transport({
  video,
  item,
  current,
  seek,
  bookmark,
  start,
  end,
}: {
  video: RefObject<HTMLVideoElement | null>
  item: Detail
  current: number
  seek: (n: number) => void
  bookmark: () => void
  start: number
  end: number
}) {
  const [playing, setPlaying] = useState(false)
  const [muted, setMuted] = useState(false)
  const [rate, setRate] = useState(1)
  const duration = item.duration_sec || 1
  const frame = 1 / (item.fps || 30)
  useEffect(() => {
    const el = video.current!
    const update = () => setPlaying(!el.paused)
    el.addEventListener('play', update)
    el.addEventListener('pause', update)
    return () => {
      el.removeEventListener('play', update)
      el.removeEventListener('pause', update)
    }
  }, [video])
  return (
    <div className="transport">
      <div className="scrub">
        {(start > 0 || end < duration) && end > start && (
          <span
            className="trimRange"
            aria-hidden="true"
            style={{ left: (100 * start) / duration + '%', width: (100 * (end - start)) / duration + '%' }}
          />
        )}
        <input
          type="range"
          aria-label="재생 위치"
          min="0"
          max={duration}
          step=".001"
          value={current}
          style={{
            background:
              'linear-gradient(to right,var(--accent) ' + (100 * current) / duration + '%,#46484d 0)',
          }}
          onChange={(e) => seek(+e.target.value)}
        />
        {item.bookmarks.map((b) => (
          <button
            key={b.id}
            className="pin"
            style={{ left: (100 * b.seconds) / duration + '%' }}
            aria-label={time(b.seconds, true) + ' 북마크로 이동'}
            title={b.note || time(b.seconds, true)}
            onClick={() => seek(b.seconds)}
          />
        ))}
      </div>
      <div className="controls">
        <IconButton
          label={playing ? '일시정지' : '재생'}
          onClick={() => (playing ? video.current?.pause() : void video.current?.play())}
        >
          {playing ? <Pause size={18} fill="currentColor" /> : <Play size={18} fill="currentColor" />}
        </IconButton>
        <IconButton
          label="이전 프레임"
          onClick={() => {
            video.current?.pause()
            seek(current - frame)
          }}
        >
          <SkipBack size={15} />
        </IconButton>
        <IconButton
          label="다음 프레임"
          onClick={() => {
            video.current?.pause()
            seek(current + frame)
          }}
        >
          <SkipForward size={15} />
        </IconButton>
        <div className="clock">
          <span>{time(current, true)}</span> / {time(duration, true)}
        </div>
        <span className="spacer" />
        <button
          className="textBtn bookmark"
          aria-label="현재 시간 북마크 (M)"
          title="현재 시간 북마크 (M)"
          onClick={bookmark}
        >
          <Bookmark size={16} />
          <span>북마크</span>
        </button>
        <select
          aria-label="재생 속도"
          value={rate}
          onChange={(e) => {
            const v = +e.target.value
            setRate(v)
            video.current!.playbackRate = v
          }}
        >
          {[0.25, 0.5, 0.75, 1, 1.25, 1.5, 2].map((v) => (
            <option value={v} key={v}>
              {v}×
            </option>
          ))}
        </select>
        <IconButton
          label={muted ? '소리 켜기' : '음소거'}
          onClick={() => {
            video.current!.muted = !muted
            setMuted(!muted)
          }}
        >
          {muted ? <VolumeX size={17} /> : <Volume2 size={17} />}
        </IconButton>
        <IconButton label="전체 화면" onClick={() => void video.current?.requestFullscreen()}>
          <Maximize size={17} />
        </IconButton>
      </div>
    </div>
  )
}

export default function Player({
  id,
  fromShot,
  config,
  queue,
  notify,
  refresh,
  close,
  move,
  hasPrev,
  hasNext,
  initialTab,
}: PlayerProps) {
  const video = useRef<HTMLVideoElement>(null)
  const [initialRange] = useState(() => {
    const query = new URLSearchParams(location.search)
    if (query.get('v') !== id || !query.has('t')) return null
    const start = Number(query.get('t'))
    const end = query.has('out') ? Number(query.get('out')) : null
    if (
      !Number.isFinite(start) ||
      start < 0 ||
      (end !== null && (!Number.isFinite(end) || !validRange(start, end)))
    )
      return null
    return { start, end }
  })
  const [item, setItem] = useState<Detail | null>(null)
  const [manifest, setManifest] = useState<Manifest | null>(null)
  const shotRequest = useRef<AbortController | null>(null)
  const [tab, setTab] = useState<Tab>(initialTab)
  const [t, setT] = useState(0)
  const [start, setStart] = useState(0)
  const [end, setEnd] = useState(0)
  const [mode, setMode] = useState('accurate')
  const [looping, setLooping] = useState(false)
  const [jobId, setJobId] = useState<number>()
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState(false)
  const [inspecting, setInspecting] = useState(true)
  const [scan, setScan] = useState(false)
  const [threshold, setThreshold] = useState(0.35)
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const base = '/api/videos/' + id
  const local = Boolean(item?.downloaded_path)
  const duration = item?.duration_sec || 0
  const valid = validRange(start, end)
  const copyRange = async () => {
    const link = new URL('/', location.href)
    link.searchParams.set('v', id)
    link.searchParams.set('t', start.toFixed(3))
    link.searchParams.set('out', end.toFixed(3))
    try {
      await navigator.clipboard.writeText(link.href)
      setError('')
      setInfo('이 PC에서 열 수 있는 구간 링크를 복사했습니다.')
    } catch {
      window.prompt('이 PC에서 열 수 있는 구간 링크', link.href)
    }
  }
  const pending = queue.items.find((j) => j.youtube_id === id && ['queued', 'running'].includes(j.state))
  const status = pending || queue.items.find((j) => j.id === jobId)
  const waiting = busy || !!pending || !!jobId
  const refetch = useCallback(async () => {
    try {
      const d = await request<Detail>('videos/' + id)
      setItem(d)
      return d
    } catch (e) {
      setError(message(e))
    }
  }, [id])
  const sync = useCallback(() => {
    void refetch()
    refresh()
  }, [refetch, refresh])
  const loadShots = useCallback(
    async (page?: { offset: number; step: number }) => {
      shotRequest.current?.abort()
      const ctrl = new AbortController()
      shotRequest.current = ctrl
      try {
        const params = page ? 'offset=' + page.offset : 'at=' + (video.current?.currentTime ?? 0)
        const m = await request<Manifest>(
          'videos/' + id + '/shots?' + params,
          undefined,
          'GET',
          ctrl.signal
        )
        if (ctrl.signal.aborted) return
        if (page && m.shots.length && video.current) {
          const position = m.shots[page.step > 0 ? 0 : m.shots.length - 1].time_sec
          video.current.currentTime = position
          setT(position)
        }
        setManifest(m)
        if (!page) setThreshold(m.threshold ?? 0.35)
      } catch (e) {
        if (!ctrl.signal.aborted) setError(message(e))
      }
    },
    [id]
  )
  useEffect(() => {
    void refetch()
  }, [refetch])
  useEffect(() => {
    if (!local || !duration || !video.current) return
    const selection =
      initialRange &&
      initialRange.start < duration &&
      (initialRange.end === null || initialRange.end <= duration + 0.001)
        ? initialRange
        : null
    setEnd(Math.min(selection?.end ?? duration, duration))
    if (selection) {
      video.current.currentTime = selection.start
      setT(selection.start)
      if (selection.end !== null) setStart(selection.start)
    }
  }, [local, duration, initialRange])
  useEffect(() => {
    if (local) void loadShots()
    return () => shotRequest.current?.abort()
  }, [local, loadShots, item?.shot_path])
  useEffect(() => {
    const el = video.current
    if (!el?.requestVideoFrameCallback || !manifest?.shots.length) return
    // timeupdate alone can miss very short cuts. Wake React only on shot changes.
    let previous = stripKey(el.currentTime, manifest.shots)
    let handle = 0
    const check = (_: number, meta: VideoFrameCallbackMetadata) => {
      const index = stripKey(meta.mediaTime, manifest.shots)
      if (index !== previous && !el.paused && !el.seeking) setT(meta.mediaTime)
      previous = index
      handle = el.requestVideoFrameCallback(check)
    }
    handle = el.requestVideoFrameCallback(check)
    return () => el.cancelVideoFrameCallback(handle)
  }, [manifest])
  useEffect(() => {
    if (!manifest?.shots.length) return
    const ahead =
      manifest.offset + manifest.shots.length < manifest.total &&
      t + 0.00001 >= manifest.shots.at(-1)!.end_sec
    const behind = manifest.offset > 0 && t + 0.00001 < manifest.shots[0].time_sec
    if (ahead || behind) {
      const timer = window.setTimeout(() => void loadShots(), 90)
      return () => clearTimeout(timer)
    }
  }, [t, manifest, loadShots])
  useEffect(() => {
    if (!jobId && pending) setJobId(pending.id)
  }, [pending, jobId])
  useEffect(() => {
    if (!jobId) return
    let cancelled = false
    const finish = (job: Job) => {
      if (cancelled || job.state === 'queued' || job.state === 'running') return
      setJobId(undefined)
      sync()
      if (job.state === 'done') {
        setInfo(
          job.kind === 'clip'
            ? '클립을 저장했습니다.'
            : job.kind === 'shots'
              ? '샷 분석을 마쳤습니다.'
              : '다운로드를 완료했습니다.'
        )
        if (job.kind === 'clip') {
          setTab('clips')
          setInspecting(true)
        }
      } else setError(job.error || '작업이 취소됐습니다.')
    }
    if (status?.id === jobId) finish(status)
    else
      request<Job>('jobs/' + jobId)
        .then(finish)
        .catch((e) => setError(message(e)))
    return () => {
      cancelled = true
    }
  }, [status, jobId, queue, sync, loadShots])
  const seek = useCallback(
    (v: number) => {
      if (!video.current) return
      video.current.currentTime = Math.max(0, Math.min(v, duration))
      setT(video.current.currentTime)
    },
    [duration]
  )
  const current = () => Math.min(video.current?.currentTime ?? 0, duration)
  const changePage = (step: number) => {
    if (!manifest) return
    const offset = manifest.offset + step * 200
    if (offset >= 0 && offset < manifest.total) void loadShots({ offset, step })
  }
  const jumpShot = (step: number) => {
    if (!manifest?.shots.length) return
    const index = manifest.shots.findLastIndex((shot) => shot.time_sec <= current() + 0.00001)
    const shot = manifest.shots[index + step]
    if (shot) seek(shot.time_sec)
    else changePage(step)
  }
  const bound = (val: number) => Math.max(0, Math.min(Math.round(val * 1000) / 1000, duration))
  const toggleLoop = () => {
    const el = video.current
    if (!el || !valid) return
    if (looping) {
      el.pause()
      setLooping(false)
      return
    }
    seek(start)
    setLooping(true)
    void el.play().catch(() => {
      setLooping(false)
      setError('선택 구간을 재생할 수 없습니다.')
    })
  }
  useEffect(() => {
    const el = video.current
    if (!looping || !el) return
    if (!valid) {
      setLooping(false)
      return
    }
    let frame = 0
    const repeat = () => {
      if (!el.seeking && (el.currentTime >= end || el.currentTime < start - 0.002)) seek(start)
      if (!el.paused) frame = requestAnimationFrame(repeat)
    }
    const resume = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(repeat)
    }
    const restart = () => {
      seek(start)
      void el.play().catch(() => setLooping(false))
    }
    el.addEventListener('playing', resume)
    el.addEventListener('ended', restart)
    resume()
    return () => {
      cancelAnimationFrame(frame)
      el.removeEventListener('playing', resume)
      el.removeEventListener('ended', restart)
    }
  }, [looping, start, end, seek, valid])
  const mark = async () => {
    setError('')
    try {
      await request('videos/' + id + '/bookmarks', { seconds: current() })
      setInspecting(true)
      setTab('marks')
      sync()
    } catch (e) {
      setError(message(e))
    }
  }
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement
      const scrubbing = target.matches('input[aria-label="재생 위치"]')
      if (
        !local ||
        editing ||
        e.isComposing ||
        (!scrubbing && target.matches('input,textarea,select')) ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey
      )
        return
      const el = video.current!
      switch (e.key.toLowerCase()) {
        case ' ':
          if (el.paused) void el.play()
          else el.pause()
          break
        case 'i':
          setStart(current())
          break
        case 'o':
          setEnd(current())
          break
        case 'l':
          toggleLoop()
          break
        case '[':
          jumpShot(-1)
          break
        case ']':
          jumpShot(1)
          break
        case 'm':
          void mark()
          break
        case ',':
        case '.':
          el.pause()
          seek(el.currentTime + (e.key === ',' ? -1 : 1) / (item?.fps || 30))
          break
        case 'arrowleft':
          seek(el.currentTime - 2)
          break
        case 'arrowright':
          seek(el.currentTime + 2)
          break
        default:
          return
      }
      e.preventDefault()
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  })
  const launch = async (type: 'download' | 'clip' | 'shots') => {
    setBusy(true)
    setError('')
    setInfo('')
    try {
      if (type === 'download') {
        const res = await request<{ jobs: number[] }>('download', { ids: [id] })
        setJobId(res.jobs[0])
        if (!res.jobs.length) sync()
      } else {
        const data = type === 'shots' ? { threshold } : { start, end, mode }
        const res = await request<{ job: number }>(
          'videos/' + id + '/' + (type === 'clip' ? 'clips' : 'shots'),
          data
        )
        setJobId(res.job)
        setScan(false)
      }
      refresh()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  const game = config.games.find((g) => g.id === item?.game)
  const focused = manifest?.shots.findLast((s) => s.time_sec <= t + 1e-5)
  const notice = error || info
  return (
    <Modal label="영상 상세" close={close} variant={'playerModal ' + (!local ? 'remote' : '')}>
      <header className="playerHeader">
        {game && (
          <>
            <Avatar game={game} />
            <span>{game.name}</span>
            <ChevronRight className="muted" size={14} />
          </>
        )}
        <b className="ellipsis">{item?.title ?? '영상 상세'}</b>
        <span className="spacer" />
        <IconButton
          label={fromShot ? '이전 샷 열기' : '이전 영상'}
          disabled={!hasPrev}
          onClick={() => move(-1)}
        >
          <ChevronLeft />
        </IconButton>
        <IconButton
          label={fromShot ? '다음 샷 열기' : '다음 영상'}
          disabled={!hasNext}
          onClick={() => move(1)}
        >
          <ChevronRight />
        </IconButton>
        <IconButton
          className="inspectorToggle"
          label={inspecting ? '정보 패널 접기' : '정보 패널 펼치기'}
          onClick={() => setInspecting(!inspecting)}
        >
          {inspecting ? <PanelRightClose size={16} /> : <PanelRightOpen size={16} />}
        </IconButton>
        <i />
        <IconButton label="닫기" onClick={close}>
          <X />
        </IconButton>
      </header>
      {item ? (
        <div className={'playerLayout ' + (inspecting ? '' : 'cinemaOnly')}>
          <main className="viewer">
            {!local ? (
              STATIC_MODE ? (
                <div className="embedWrap">
                  <iframe
                    className="embed"
                    src={'https://www.youtube.com/embed/' + id}
                    title={item.title}
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                    allowFullScreen
                    referrerPolicy="strict-origin-when-cross-origin"
                  />
                </div>
              ) : (
                <div className="remotePoster">
                  <img src={poster(id)} alt={item.title} />
                  <a href={item.url} target="_blank" rel="noreferrer" className="onYT">
                    <Play size={18} fill="currentColor" />
                    YouTube에서 재생
                    <ExternalLink size={14} />
                  </a>
                </div>
              )
            ) : (
              <>
                <div className="movie">
                  <video
                    ref={video}
                    playsInline
                    preload="auto"
                    src={base + '/media'}
                    onTimeUpdate={(e) => setT(e.currentTarget.currentTime)}
                    onError={() => setError('원본을 재생하지 못했습니다. 로컬 파일을 확인하세요.')}
                    onClick={() =>
                      video.current?.paused ? void video.current.play() : video.current?.pause()
                    }
                  />
                </div>
                <Transport
                  video={video}
                  item={item}
                  current={t}
                  seek={seek}
                  bookmark={() => void mark()}
                  start={start}
                  end={end}
                />
                <ShotStrip
                  id={id}
                  base={base}
                  manifest={manifest}
                  current={t}
                  seek={seek}
                  changePage={changePage}
                  busy={waiting}
                  analyze={() => setScan(!scan)}
                />
                {scan && (
                  <div className="scanSettings">
                    장면 감지 기준
                    <input
                      aria-label="장면 감지 기준"
                      type="range"
                      value={threshold}
                      min=".05"
                      max=".95"
                      step=".05"
                      onChange={(e) => setThreshold(+e.target.value)}
                    />
                    <strong>{threshold.toFixed(2)}</strong>
                    <button className="secondary" onClick={() => void launch('shots')}>
                      다시 분석
                    </button>
                  </div>
                )}
                <section className="trimPanel">
                  <div className="trimLine">
                    <TimeInput label="IN" set={(n) => setStart(bound(n))} now={current} value={start} />
                    <span className="dash">—</span>
                    <TimeInput label="OUT" set={(n) => setEnd(bound(n))} now={current} value={end} />
                    <small className={!valid ? 'invalid' : ''}>
                      {valid ? (end - start).toFixed(2) + '초' : '구간 확인'}
                    </small>
                    {focused && (
                      <IconButton
                        label="현재 샷을 IN/OUT으로 설정"
                        onClick={() => {
                          setStart(focused.time_sec)
                          setEnd(Math.min(duration, focused.end_sec))
                        }}
                      >
                        <Film size={16} />
                      </IconButton>
                    )}
                    <IconButton
                      label={looping ? '구간 반복 중지 (L)' : '선택 구간 반복 (L)'}
                      onClick={toggleLoop}
                      active={looping}
                      disabled={!valid}
                    >
                      <Repeat2 size={17} />
                    </IconButton>
                    <IconButton
                      label="선택 구간 로컬 링크 복사"
                      onClick={() => void copyRange()}
                      disabled={!valid}
                    >
                      <Link2 size={17} />
                    </IconButton>
                    <span className="spacer" />
                    <select
                      value={mode}
                      onChange={(e) => setMode(e.target.value)}
                      aria-label="내보내기 방식"
                    >
                      <option value="accurate">정밀</option>
                      <option value="copy">빠른 복사</option>
                    </select>
                    <button
                      className="primary"
                      disabled={!valid || waiting}
                      onClick={() => void launch('clip')}
                    >
                      <Scissors size={16} />
                      클립 내보내기
                    </button>
                  </div>
                  <p className="trimTip">
                    {mode === 'copy' ? (
                      '빠른 복사는 원본 키프레임에 따라 시작 위치가 달라질 수 있습니다.'
                    ) : (
                      <>
                        <kbd>I</kbd>
                        <kbd>O</kbd>구간 설정 <kbd>Space</kbd>재생 <kbd>,</kbd>
                        <kbd>.</kbd>프레임 <kbd>[</kbd>
                        <kbd>]</kbd>샷 이동 <kbd>L</kbd>반복 <kbd>M</kbd>북마크
                      </>
                    )}
                  </p>
                </section>
              </>
            )}
            {!local && !STATIC_MODE && (
              <div className="remoteAction">
                <div>
                  <b>로컬에 보관</b>
                  <p>다운로드 후 샷 탐색과 구간 내보내기를 사용할 수 있습니다.</p>
                </div>
                <button className="primary" disabled={waiting} onClick={() => void launch('download')}>
                  {waiting ? <LoaderCircle className="spin" size={17} /> : <Download size={17} />}
                  {waiting ? '대기열에 추가됨' : '다운로드'}
                </button>
              </div>
            )}
            {!local && STATIC_MODE && (
              <div className="remoteAction staticAction">
                <div>
                  <b>YouTube에서 열기</b>
                  <p>정적 카탈로그는 YouTube 임베드로 재생합니다. 원본 화질과 설명은 YouTube에서 확인하세요.</p>
                </div>
                <a className="primary onYTLink" href={item.url} target="_blank" rel="noreferrer">
                  <Play size={16} fill="currentColor" />
                  YouTube에서 열기
                  <ExternalLink size={14} />
                </a>
              </div>
            )}
            {waiting && (
              <div className="inlineProgress">
                <LoaderCircle size={16} className="spin" />
                {queue.paused ? '대기열 일시 정지' : status?.stage || '작업 대기 중'}
                <progress value={status?.progress ?? 0} max={1} />
              </div>
            )}
            {notice && (
              <button
                className={'inlineNotice ' + (error ? 'error' : '')}
                onClick={() => {
                  setError('')
                  setInfo('')
                }}
              >
                {error ? <CircleAlert size={16} /> : <Check size={16} />}
                {notice}
                <X size={14} />
              </button>
            )}
          </main>
          <aside className="inspector">
            <div className="tabs">
              {(
                (STATIC_MODE
                  ? [['info', '정보']]
                  : [
                      ['info', '정보'],
                      ['marks', '북마크 ' + item.bookmarks.length],
                      ['clips', '클립 ' + item.clips.length],
                    ]) as [Tab, string][]
              ).map(([k, v]) => (
                <button key={k} className={tab === k ? 'chosen' : ''} onClick={() => setTab(k)}>
                  {v}
                </button>
              ))}
            </div>
            <div className="inspectBody">
              {tab === 'info' ? (
                <>
                  <h2>{item.title}</h2>
                  <a href={item.url} className="sourceLink" target="_blank" rel="noreferrer">
                    <Tier value={item.source_tier} />
                    {item.channel}
                    <SquareArrowOutUpRight size={13} />
                  </a>
                  <dl>
                    {[
                      ['카테고리', config.categories[item.category]],
                      ['하위 유형', subtypes[item.sub_type] ?? item.sub_type],
                      ['캐릭터', item.characters.join(', ')],
                      ['게임 버전', item.version],
                      ['언어', regions[item.locale] ?? item.locale],
                      ['공개일', item.release_date?.replaceAll('-', '.')],
                      ['재생 시간', time(item.duration_sec)],
                      ...(local
                        ? [
                            [
                              '원본',
                              item.width +
                                ' × ' +
                                item.height +
                                ' · ' +
                                Number(item.fps?.toFixed(2)) +
                                ' fps',
                            ],
                          ]
                        : []),
                    ].map(([key, value]) => (
                      <div key={key}>
                        <dt>{key}</dt>
                        <dd
                          className={
                            ['게임 버전', '공개일', '재생 시간', '원본'].includes(key ?? '') ? 'mono' : ''
                          }
                        >
                          {value || '—'}
                        </dd>
                      </div>
                    ))}
                  </dl>
                  <div className="tagHeading">연출 태그</div>
                  <div className="editTags">
                    {item.tags.map((k) => (
                      <span className="tagChoice" key={k} title={k}>
                        {config.tags[k] ?? k}
                      </span>
                    ))}
                    {!item.tags.length && <small className="muted">지정한 태그 없음</small>}
                  </div>
                  {!STATIC_MODE && (
                    <button className="secondary stretch" onClick={() => setEditing(true)}>
                      <Pencil size={15} />
                      분류 편집
                    </button>
                  )}
                  {local && (
                    <a className="textBtn stretch" href={base + '/media?save=true'}>
                      <ArrowDownToLine size={15} />
                      원본 MP4 저장
                    </a>
                  )}
                </>
              ) : tab === 'marks' ? (
                <>
                  {item.bookmarks.map((mark) => (
                    <BookmarkRow
                      key={mark.id}
                      mark={mark}
                      local={local}
                      seek={seek}
                      sync={sync}
                      notify={notify}
                    />
                  ))}
                  {!item.bookmarks.length && (
                    <div className="empty">
                      <Bookmark />
                      {local ? (
                        '재생 중 M 키로 순간을 기록하세요.'
                      ) : (
                        <button
                          className="secondary"
                          onClick={async () => {
                            try {
                              await request('videos/' + id + '/pin', {})
                              sync()
                            } catch (e) {
                              setError(message(e))
                            }
                          }}
                        >
                          영상 북마크
                        </button>
                      )}
                    </div>
                  )}
                </>
              ) : (
                <>
                  {item.clips.map((c) => (
                    <div key={c.id} className="clipRow">
                      <button
                        title="이 구간 다시 선택"
                        onClick={() => {
                          setStart(c.start_sec)
                          setEnd(c.end_sec)
                          seek(c.start_sec)
                        }}
                      >
                        <span>
                          {time(c.start_sec, true)} – {time(c.end_sec, true)}
                        </span>
                        <small>
                          {c.duration_sec.toFixed(2)}초 · {c.mode === 'copy' ? '빠른 복사' : '정밀'}
                        </small>
                      </button>
                      <a
                        className="iconBtn"
                        href={'/api/clips/' + c.id}
                        aria-label="클립 재생"
                        target="_blank"
                        rel="noreferrer"
                      >
                        <Play size={14} />
                      </a>
                      <a
                        className="iconBtn"
                        href={'/api/clips/' + c.id + '?save=true'}
                        aria-label="클립 파일 저장"
                      >
                        <Download size={16} />
                      </a>
                    </div>
                  ))}
                  {!item.clips.length && (
                    <div className="empty">
                      <Scissors />
                      내보낸 클립이 없습니다.
                    </div>
                  )}
                </>
              )}
            </div>
          </aside>
        </div>
      ) : error ? (
        <p className="error">{error}</p>
      ) : (
        <Loading />
      )}
      {editing && item && (
        <EditDialog
          config={config}
          ids={[id]}
          video={item}
          onClose={() => setEditing(false)}
          notify={notify}
          saved={sync}
        />
      )}
    </Modal>
  )
}
