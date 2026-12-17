import { useEffect, useRef, useState } from 'react'
import {
  ArrowDownToLine,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  ExternalLink,
  FileVideo,
  ListPlus,
  Pause,
  Play,
  RotateCw,
  ScanLine,
  Scissors,
  Search,
  X,
} from 'lucide-react'
import {
  type Config,
  type Job,
  type Notify,
  type Queue,
  activeCount,
  fmt,
  message,
  regions,
  request,
  tiers,
  toggle,
} from './api'
import { IconButton, Modal, SectionTitle, Tier } from './ui'

export function IndexDialog({
  config,
  game,
  close,
  notify,
  queued,
}: {
  config: Config
  game?: string
  close: () => void
  notify: Notify
  queued: () => void
}) {
  const [current, setCurrent] = useState(game || config.games[0].id)
  const [tier, setTier] = useState('')
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(50)
  const [ids, setIds] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const visible = config.sources.filter(
    (s) =>
      (!current || s.game === current) &&
      (!tier || tier === s.tier) &&
      [s.name, s.id, s.playlist, s.query, regions[s.locale]]
        .join(' ')
        .toLowerCase()
        .includes(query.trim().toLowerCase())
  )
  const all = visible.length > 0 && visible.every((s) => ids.includes(s.id))
  const submit = async () => {
    setBusy(true)
    try {
      await request('index', { sources: ids, limit })
      notify(ids.length + '개 출처의 색인을 대기열에 추가했습니다.')
      queued()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal label="영상 수집" close={close} variant="indexModal">
      <SectionTitle
        title="영상 수집"
        close={close}
        info="등록한 채널과 재생목록에서 영상 정보를 수집합니다. 원본은 선택한 영상만 다운로드합니다."
      />
      <div className="sourceControls">
        <select aria-label="수집할 게임" value={current} onChange={(e) => setCurrent(e.target.value)}>
          <option value="">전체 게임</option>
          {config.games.map((g) => (
            <option value={g.id} key={g.id}>
              {g.name}
            </option>
          ))}
        </select>
        <select aria-label="수집할 출처" value={tier} onChange={(e) => setTier(e.target.value)}>
          <option value="">모든 출처</option>
          {Object.entries(tiers).map(([key, value]) => (
            <option value={key} key={key}>
              {value}
            </option>
          ))}
        </select>
        <label className="popSearch">
          <Search size={15} />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="채널 · 재생목록 검색"
          />
        </label>
      </div>
      <div className="sourceAll">
        <button
          className="textBtn"
          onClick={() =>
            setIds(
              all
                ? ids.filter((id) => !visible.some((s) => s.id === id))
                : [...new Set([...ids, ...visible.map((s) => s.id)])]
            )
          }
        >
          {all ? '현재 목록 해제' : '현재 목록 전체 선택'} ({visible.length})
        </button>
        {!!ids.length && (
          <button className="textBtn" onClick={() => setIds([])}>
            모두 해제
          </button>
        )}
      </div>
      <div className="sourceList">
        {visible.map((s) => (
          <div className="sourceRow" key={s.id}>
            <button
              className="option"
              role="checkbox"
              aria-checked={ids.includes(s.id)}
              onClick={() => setIds(toggle(ids, s.id))}
            >
              <span className="check">{ids.includes(s.id) && <Check size={13} />}</span>
              <span className="sourceText">
                <b className="ellipsis">{s.playlist || s.query || s.name}</b>
                <small className="ellipsis">
                  {config.games.find((g) => g.id === s.game)?.name} ·{' '}
                  {s.playlist || s.query ? s.name : '채널 전체'} · {s.locale}
                </small>
              </span>
              <Tier value={s.tier} />
            </button>
            <a
              className="iconBtn"
              aria-label="출처 원본 열기"
              target="_blank"
              rel="noreferrer"
              href={s.url}
            >
              <ExternalLink size={15} />
            </a>
          </div>
        ))}
        {!visible.length && <p className="empty">해당하는 출처가 없습니다.</p>}
      </div>
      {!!error && <p className="error">{error}</p>}
      <footer className="modalActions">
        <label className="sourceLimit">
          출처당 최대
          <select value={limit} onChange={(e) => setLimit(+e.target.value)}>
            {[10, 25, 50, 100, 250, 500].map((n) => (
              <option key={n} value={n}>
                {n}개
              </option>
            ))}
          </select>
        </label>
        <button className="primary" disabled={!ids.length || busy} onClick={submit}>
          <ListPlus size={17} />
          {fmt(ids.length)}개 출처 수집
        </button>
      </footer>
    </Modal>
  )
}

const names = { download: '다운로드', shots: '샷 분석', clip: '클립 내보내기', index: '소스 수집' }
const states = { running: '진행 중', queued: '대기 중', failed: '실패', done: '완료', cancelled: '취소' }
const icons = { download: ArrowDownToLine, shots: ScanLine, clip: Scissors, index: ListPlus }
export function QueueDrawer({
  queue,
  close,
  refresh,
  notify,
  open,
}: {
  queue: Queue
  close: () => void
  refresh: () => void
  notify: Notify
  open: (v: string) => void
}) {
  const [page, setPage] = useState(0)
  const [filter, setFilter] = useState<Job['state'] | ''>('')
  const [results, setResults] = useState<Job[]>([])
  const list = useRef<HTMLElement>(null)
  const count = activeCount(queue)
  const total = Object.values(queue.counts).reduce((a, b) => a + b, 0)
  const matches = filter ? (queue.counts[filter] ?? 0) : total
  const pages = Math.max(1, Math.ceil(matches / 50))
  const remote = !!filter || page > 0
  const items = remote ? results : queue.items
  useEffect(() => {
    setPage((n) => Math.min(n, pages - 1))
  }, [pages])
  useEffect(() => {
    list.current?.scrollTo(0, 0)
    setResults([])
  }, [page, filter])
  useEffect(() => {
    if (!remote) return
    const ctrl = new AbortController()
    const params = new URLSearchParams({ limit: '50', offset: String(page * 50) })
    if (filter) params.set('state', filter)
    request<Queue>('queue?' + params, undefined, 'GET', ctrl.signal)
      .then((r) => setResults(r.items))
      .catch((e) => {
        if (!ctrl.signal.aborted) notify(message(e), true)
      })
    return () => ctrl.abort()
  }, [page, filter, queue, remote, notify])
  const action = async (path: string, body?: unknown) => {
    try {
      await request(path, body ?? {})
      refresh()
    } catch (e) {
      notify(message(e), true)
    }
  }
  return (
    <Modal label="작업 대기열" close={close} variant="queueDrawer">
      <SectionTitle title="작업 대기열" close={close} />
      <div className="queueSummary">
        <div>
          <b>{queue.paused ? '일시 정지' : count ? '처리 중' : '대기 중인 작업 없음'}</b>
          <p>
            대기 {queue.counts.queued ?? 0} · 완료 {queue.counts.done ?? 0} · 실패{' '}
            {queue.counts.failed ?? 0}
          </p>
        </div>
        <button className="secondary" onClick={() => action('queue/pause', { paused: !queue.paused })}>
          {queue.paused ? <Play size={14} /> : <Pause size={14} />}
          {queue.paused ? '다시 시작' : '일시 정지'}
        </button>
      </div>
      {queue.paused &&
        (queue.rate_limit_job ? (
          <p role="alert" className="queueLimit">
            <b>작업 #{queue.rate_limit_job}에서 요청 제한이 발생했습니다 (HTTP 429).</b>
            제한이 풀리면 실패 목록에서 해당 작업을 재시도하고 대기열을 다시 시작하세요.
          </p>
        ) : (
          <p className="hint muted">진행 중인 작업을 마친 뒤 다음 작업부터 멈춥니다.</p>
        ))}
      {!!total && (
        <div className="jobPages">
          <select
            aria-label="작업 상태"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value as typeof filter)
              setPage(0)
            }}
          >
            <option value="">모든 작업 ({fmt(total)})</option>
            {(Object.keys(states) as Job['state'][]).map((k) => (
              <option key={k} value={k}>
                {states[k]} ({fmt(queue.counts[k] ?? 0)})
              </option>
            ))}
          </select>
          {pages > 1 && (
            <>
              <IconButton label="이전 작업 페이지" disabled={!page} onClick={() => setPage(page - 1)}>
                <ChevronLeft size={16} />
              </IconButton>
              <span>
                {fmt(page + 1)} / {fmt(pages)}
              </span>
              <IconButton
                label="다음 작업 페이지"
                disabled={page >= pages - 1}
                onClick={() => setPage(page + 1)}
              >
                <ChevronRight size={16} />
              </IconButton>
            </>
          )}
        </div>
      )}
      <section className="jobList" ref={list}>
        {items.map((job) => {
          const Icon = icons[job.kind]
          return (
            <div className={'job ' + job.state} key={job.id}>
              <div className="jobLine">
                <Icon size={16} />
                {names[job.kind]} <span>#{job.id}</span>
                <b>{states[job.state]}</b>
              </div>
              {job.youtube_id ? (
                <button className="jobTitle" onClick={() => open(job.youtube_id!)}>
                  {job.title}
                </button>
              ) : (
                <div className="jobTitle">
                  {job.params.sources?.length}개 출처 · {job.params.sources?.slice(0, 3).join(', ')}
                </div>
              )}
              {job.state === 'running' && <progress value={job.progress} max={1} />}
              <div className="jobDetails">
                {job.state === 'running' ? (
                  <span>
                    {job.stage} · {Math.round(job.progress * 100)}%
                  </span>
                ) : (
                  <span>
                    {new Date(job.updated_at).toLocaleString('ko-KR', {
                      month: 'short',
                      day: 'numeric',
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                    {job.result?.shot_count ? ' · ' + job.result.shot_count + '컷' : ''}
                    {job.kind === 'index' && job.result ? ' · ' + job.result.accepted + '건 통과' : ''}
                  </span>
                )}
                {job.kind === 'clip' && job.result?.id && (
                  <a className="textBtn" href={'/api/clips/' + job.result.id + '?save=true'}>
                    <FileVideo size={15} />
                    저장
                  </a>
                )}
                {job.state === 'queued' && (
                  <IconButton onClick={() => action('jobs/' + job.id + '/cancel')} label="대기 취소">
                    <X size={16} />
                  </IconButton>
                )}
                {['failed', 'cancelled'].includes(job.state) && (
                  <button className="textBtn" onClick={() => action('jobs/' + job.id + '/retry')}>
                    <RotateCw size={14} />
                    재시도
                  </button>
                )}
              </div>
              {job.error && (
                <p className="error">
                  <CircleAlert size={14} />
                  {job.error}
                </p>
              )}
            </div>
          )
        })}
        {!matches && (
          <div className="empty">
            <ListPlus />
            {total ? '해당 상태의 작업이 없습니다.' : '아직 추가한 작업이 없습니다.'}
          </div>
        )}
      </section>
    </Modal>
  )
}
