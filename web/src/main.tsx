import { createRoot } from 'react-dom/client'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ArrowUpDown,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  Download,
  Film,
  Grid2x2,
  Grid3x3,
  Image,
  Inbox,
  LayoutGrid,
  ListChecks,
  ListVideo,
  Menu,
  PanelLeftOpen,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  SearchX,
  X,
} from 'lucide-react'
import '@fontsource-variable/inter/index.css'
import 'pretendard/dist/web/variable/pretendardvariable.css'
import './style.css'
import './responsive.css'
import {
  type Config,
  type Filtering,
  type Job,
  type Notify,
  type Page,
  type Queue,
  type Scope,
  type Stats,
  type Task,
  type Video,
  activeCount,
  cardKey,
  nameFor,
  type Filter,
  emptyQueue,
  fmt,
  message,
  request,
  scopes,
  sorts,
  STATIC_MODE,
  toggle,
} from './api'
import Sidebar from './Sidebar'
import { VideoCard } from './Gallery'
import { Dropdown, EditDialog, IconButton, Loading } from './ui'
import { IndexDialog, QueueDrawer } from './Jobs'
import Player from './Player'

const pageSize = 48
type Layout = 'wall' | 'grid'
function Pager({ page, total, to }: { page: number; total: number; to: (page: number) => void }) {
  const count = Math.ceil(total / pageSize)
  if (count <= 1) return null
  const first = Math.max(0, Math.min(page - 2, count - 5))
  return (
    <div className="pager">
      <IconButton disabled={page === 0} label="이전 페이지" onClick={() => to(page - 1)}>
        <ChevronLeft size={17} />
      </IconButton>
      {first > 0 && (
        <>
          <button onClick={() => to(0)}>1</button>
          {first > 1 && <span>…</span>}
        </>
      )}
      {Array.from({ length: Math.min(count, 5) }, (_, i) => i + first).map((n) => (
        <button key={n} className={page === n ? 'current' : ''} onClick={() => to(n)}>
          {n + 1}
        </button>
      ))}
      {first + 5 < count && (
        <>
          {first + 6 < count && <span>…</span>}
          <button onClick={() => to(count - 1)}>{count}</button>
        </>
      )}
      <IconButton disabled={page === count - 1} label="다음 페이지" onClick={() => to(page + 1)}>
        <ChevronRight size={17} />
      </IconButton>
    </div>
  )
}

function App() {
  const [config, setConfig] = useState<Config>()
  const [stats, setStats] = useState<Stats | null>(null)
  const [filters, setFilters] = useState<Filtering>({})
  const [scope, setScope] = useState<Scope>('total')
  const [query, setQuery] = useState('')
  const [q, setQ] = useState('')
  const [sort, setSort] = useState('discover')
  const [layout, setLayout] = useState<Layout>(() =>
    localStorage.getItem('ca-layout') === 'grid' ? 'grid' : 'wall'
  )
  const [shotMode, setShotMode] = useState(() => localStorage.getItem('ca-wall-mode') === 'shots')
  const [density, setDensity] = useState(() =>
    ['1', '2', '3', '4', '5'].includes(localStorage.getItem('ca-size') ?? '')
      ? localStorage.getItem('ca-size')!
      : '3'
  )
  const [analyze, setAnalyze] = useState(false)
  const [shotIndex, setShotIndex] = useState<number>()
  const [showMarks, setShowMarks] = useState(false)
  const wall = layout === 'wall'
  const shots = wall && shotMode
  const [page, setPage] = useState(0)
  const [data, setData] = useState<Page>()
  const [queue, setQueue] = useState<Queue>(emptyQueue)
  const [task, setTask] = useState<Task>(null)
  const [player, setPlayer] = useState<string | null>(() => {
    const id = new URLSearchParams(location.search).get('v')
    return id && /^[\w-]{11}$/.test(id) ? id : null
  })
  const [revision, setRevision] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [collapsed, collapse] = useState(() => localStorage.getItem('ca-rail') === 'hidden')
  const [mobile, setMobile] = useState(false)
  const [bulk, setBulk] = useState(false)
  const [editing, setEditing] = useState(false)
  const [selected, setSelected] = useState<string[]>([])
  const [toast, setToast] = useState<{ message: string; bad: boolean }>()
  const [pending, setPending] = useState<string[]>([])
  const searchBar = useRef<HTMLInputElement>(null)
  const container = useRef<HTMLDivElement>(null)
  const pageMove = useRef<{ target: number; direction: number } | null>(null)
  const seen = useRef<string | null>(null)
  const notify: Notify = useCallback((msg, bad = false) => setToast({ message: msg, bad }), [])
  const refresh = useCallback(() => setRevision((n) => n + 1), [])
  const active = activeCount(queue)
  const openEntry = useCallback((v: Video, marks = false) => {
    const url = new URL(location.href)
    url.searchParams.set('v', v.youtube_id)
    url.searchParams.delete('out')
    if (v.shot) url.searchParams.set('t', String(v.shot.time_sec))
    else url.searchParams.delete('t')
    history.replaceState(null, '', url)
    setShotIndex(v.shot?.index)
    setShowMarks(marks)
    setPlayer(v.youtube_id)
  }, [])
  const syncQueue = useCallback(async () => {
    try {
      const result = await request<Queue>('queue')
      const key = JSON.stringify([result.counts.done, result.counts.failed, result.counts.cancelled])
      if (seen.current && key !== seen.current) refresh()
      seen.current = key
      setQueue(result)
    } catch (e) {
      notify(message(e), true)
    }
  }, [refresh, notify])
  useEffect(() => {
    request<Config>('config')
      .then(setConfig)
      .catch((e) => setError(message(e)))
  }, [])
  useEffect(() => {
    request<Stats>('stats')
      .then(setStats)
      .catch((e) => setError(message(e)))
    if (!STATIC_MODE) void syncQueue()
  }, [revision, syncQueue])
  useEffect(() => {
    if (STATIC_MODE) return
    const id = setInterval(syncQueue, active || task === 'queue' ? 1250 : 9000)
    return () => clearInterval(id)
  }, [syncQueue, active, task])
  useEffect(() => {
    const id = setTimeout(() => {
      setQ(query)
      setPage(0)
    }, 240)
    return () => clearTimeout(id)
  }, [query])
  useEffect(() => {
    const ctrl = new AbortController()
    const params = new URLSearchParams({
      q,
      sort,
      offset: String(page * pageSize),
      limit: String(pageSize),
    })
    for (const [key, values] of Object.entries(filters)) {
      for (const val of values) params.append(key, val)
    }
    if (scope !== 'total') params.set(scope, 'true')
    const visual = shots || analyze || !!filters.tone?.length
    if (visual) {
      params.set('mode', shots ? 'shots' : 'videos')
      params.set('analyze', String(analyze))
    }
    let timer = 0
    setLoading(true)
    const load = async () => {
      try {
        const result = await request<Page>(
          (visual ? 'wall?' : 'videos?') + params,
          undefined,
          'GET',
          ctrl.signal
        )
        if (ctrl.signal.aborted) return
        setError('')
        const move = pageMove.current
        pageMove.current = null
        const indexing = !!result.colors && result.colors.processed < result.colors.total
        if (page && result.total <= result.offset && !indexing) {
          setPage(Math.max(0, Math.ceil(result.total / pageSize) - 1))
          return
        }
        setData(result)
        if (indexing) timer = window.setTimeout(load, 120)
        if (move && move.target === page) {
          const next = result.items.at(move.direction > 0 ? 0 : -1)
          if (next) openEntry(next)
        }
      } catch (e) {
        if (ctrl.signal.aborted) return
        const move = pageMove.current
        pageMove.current = null
        if (move) setPage(move.target - move.direction)
        setError(message(e))
      } finally {
        if (!ctrl.signal.aborted) setLoading(false)
      }
    }
    void load()
    return () => {
      ctrl.abort()
      clearTimeout(timer)
    }
  }, [page, sort, q, filters, scope, revision, shots, analyze, openEntry])
  useEffect(() => {
    container.current?.scrollTo(0, 0)
    setSelected([])
  }, [page, sort, q, scope, filters, shots])
  useEffect(() => {
    if (!toast) return
    const id = setTimeout(() => setToast(undefined), 3800)
    return () => clearTimeout(id)
  }, [toast])

  useEffect(() => {
    const desktop = matchMedia('(min-width:961px)')
    const close = () => {
      if (desktop.matches) setMobile(false)
    }
    desktop.addEventListener('change', close)
    return () => desktop.removeEventListener('change', close)
  }, [])
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (player || task || editing) return
      if (
        (e.key === '/' && document.activeElement?.tagName !== 'INPUT') ||
        ((e.ctrlKey || e.metaKey) && e.key === 'k')
      ) {
        e.preventDefault()
        searchBar.current?.focus()
      }
      if (e.key === 'Escape') {
        setMobile(false)
        setBulk(false)
        setSelected([])
      }
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [player, task, editing])
  const closePlayer = () => {
    pageMove.current = null
    const url = new URL(location.href)
    url.searchParams.delete('v')
    url.searchParams.delete('t')
    url.searchParams.delete('out')
    history.replaceState(null, '', url)
    setPlayer(null)
    setShotIndex(undefined)
    setShowMarks(false)
    if (player) {
      requestAnimationFrame(() => {
        const card = container.current?.querySelector<HTMLElement>(
          `[data-card-key="${player}${shotIndex ? ':' + shotIndex : ''}"]`
        )
        card?.scrollIntoView({ block: 'nearest' })
      })
    }
  }
  const go = (v: Scope) => {
    setScope(v)
    setFilters({})
    setQuery('')
    setQ('')
    setPage(0)
    setMobile(false)
    setBulk(false)
  }
  const update = (f: Filtering) => {
    setPage(0)
    setFilters(f)
  }
  const changeLayout = (next: Layout, mode = shotMode) => {
    if ((next === 'wall' && mode) !== shots) {
      setPage(0)
      setBulk(false)
      setData(undefined)
    }
    setLayout(next)
    setShotMode(mode)
    localStorage.setItem('ca-layout', next)
    localStorage.setItem('ca-wall-mode', mode ? 'shots' : 'videos')
  }
  const toggleRail = () => {
    localStorage.setItem('ca-rail', collapsed ? 'open' : 'hidden')
    collapse(!collapsed)
  }
  const pin = async (v: Video) => {
    if (v.shot ? v.shot.marked : v.bookmark_count) return openEntry(v, true)
    try {
      const path = 'videos/' + v.youtube_id
      if (v.downloaded_path) await request(path + '/bookmarks', { seconds: v.shot?.time_sec ?? 0 })
      else await request(path + '/pin', {})
      notify(v.shot ? '이 샷을 북마크에 추가했습니다.' : '영상을 북마크에 추가했습니다.')
      refresh()
    } catch (e) {
      notify(message(e), true)
    }
  }
  const download = async (ids: string[]) => {
    setPending((p) => [...p, ...ids])
    try {
      const result = await request<{ jobs: number[] }>('download', { ids })
      notify(
        result.jobs.length
          ? fmt(result.jobs.length) + '개 영상을 다운로드 대기열에 추가했습니다.'
          : '이미 다운로드한 영상입니다.'
      )
      await syncQueue()
      if (result.jobs.length) refresh()
      if (bulk) {
        setBulk(false)
        setSelected([])
      }
    } catch (e) {
      notify(message(e), true)
    } finally {
      setPending((p) => p.filter((id) => !ids.includes(id)))
    }
  }
  const position =
    data?.items.findIndex((v) => v.youtube_id === player && v.shot?.index === shotIndex) ?? -1
  const canBrowse = !loading && position >= 0 && !!data
  const moveVideo = (direction: number) => {
    if (!player || !data || !canBrowse || pageMove.current) return
    const next = data.items[position + direction]
    if (next) {
      openEntry(next)
      return
    }
    // Reuse the current query so crossing a page keeps every search and facet in effect.
    const target = page + direction
    if (target < 0 || target * pageSize >= data.total) return
    pageMove.current = { target, direction }
    setPage(target)
  }
  const queued = (v: Video) =>
    pending.includes(v.youtube_id) ||
    !!v.queue_state ||
    queue.items.some(
      (j: Job) =>
        j.youtube_id === v.youtube_id && j.kind === 'download' && ['queued', 'running'].includes(j.state)
    )
  const singleGame =
    filters.game?.length === 1 ? config?.games.find((g) => g.id === filters.game?.[0]) : undefined
  const chips = Object.entries(filters).flatMap(([field, values]) =>
    values.map((key) => [field, key] as [Filter, string])
  )
  const removeFilter = (field: Filter, key: string) => {
    const next = { ...filters, [field]: toggle(filters[field] ?? [], key) }
    if (!next[field]?.length) delete next[field]
    if (field === 'category') delete next.sub_type
    update(next)
  }
  const check = (v: string) => {
    setBulk(true)
    setSelected(toggle(selected, v))
  }
  if (!config)
    return error ? (
      <div className="empty">
        <CircleAlert />
        {error}
        <button className="secondary" onClick={() => location.reload()}>
          다시 연결
        </button>
      </div>
    ) : (
      <Loading />
    )
  return (
    <div className={'app' + (collapsed ? ' compact' : '') + (mobile ? ' mobileOpen' : '')}>
      {mobile && (
        <button tabIndex={-1} aria-hidden="true" className="scrim" onClick={() => setMobile(false)} />
      )}
      <Sidebar
        {...{ config, stats, scope, filters, go, analyze, shots }}
        facets={data?.facets ?? {}}
        colors={data?.colors}
        onAnalyze={setAnalyze}
        set={update}
        hide={() => setMobile(false)}
        collapse={toggleRail}
        reset={() => {
          go('total')
          changeLayout('wall', false)
        }}
      />
      <main className="workspace" inert={mobile}>
        <header className="topbar">
          <IconButton className="mobileBtn" label="메뉴 열기" onClick={() => setMobile(true)}>
            <Menu />
          </IconButton>
          {collapsed && (
            <IconButton className="expandBtn" label="사이드바 펼치기" onClick={toggleRail}>
              <PanelLeftOpen size={20} />
            </IconButton>
          )}
          <div className="search">
            <Search size={16} />
            <input
              ref={searchBar}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') {
                  setQuery('')
                  e.currentTarget.blur()
                }
              }}
              aria-label="영상 검색"
              placeholder={STATIC_MODE ? '제목, 캐릭터, 태그 검색' : '제목, 캐릭터, 태그, 메모 검색'}
              maxLength={180}
            />
            {query ? (
              <IconButton label="검색어 지우기" onClick={() => setQuery('')}>
                <X size={16} />
              </IconButton>
            ) : (
              <kbd>Ctrl K</kbd>
            )}
          </div>
          <span className="spacer" />
          <div className="viewToggle" role="group" aria-label="보기 방식">
            <button
              title="월 뷰"
              aria-label="월 뷰"
              aria-pressed={wall}
              onClick={() => changeLayout('wall')}
            >
              <Grid3x3 size={15} />
              <span>Wall View</span>
            </button>
            <button
              title="카드 그리드"
              aria-label="카드 그리드"
              aria-pressed={!wall}
              onClick={() => changeLayout('grid')}
            >
              <LayoutGrid size={15} />
              <span>Card Grid</span>
            </button>
          </div>
          {!STATIC_MODE && (
            <>
              <i className="divider" />
              <button
                className={'queueBtn ' + (active ? 'active' : '')}
                onClick={() => setTask('queue')}
                title="작업 대기열"
                aria-label="작업 대기열"
              >
                <ListVideo size={19} />
                <span>대기열</span>
                {queue.paused ? <b>정지</b> : active > 0 && <b>{active}</b>}
              </button>
              <button className="primary collect" onClick={() => setTask('index')} aria-label="영상 수집">
                <Plus size={17} strokeWidth={2.4} />
                <span>영상 수집</span>
              </button>
            </>
          )}
        </header>
        <div className="titleRow">
          <div className="browseTabs" role="group" aria-label="탐색 단위">
            <button aria-label="영상" aria-pressed={!shots} onClick={() => changeLayout(layout, false)}>
              <Film size={15} />
              영상{!shots && <b className="total">{fmt(data?.total ?? 0)}</b>}
            </button>
            {!STATIC_MODE && (
              <button aria-label="추출 샷" aria-pressed={shots} onClick={() => changeLayout('wall', true)}>
                <Image size={15} />
                추출 샷{shots && <b className="total">{fmt(data?.total ?? 0)}</b>}
              </button>
            )}
          </div>
          <h1 className="srOnly">
            {scope === 'total' ? '전체' : scopes[scope]} {shots ? '추출 샷' : '영상'}{' '}
            {fmt(data?.total ?? 0)}개
          </h1>
          <span className="spacer" />
          {!shots && !STATIC_MODE && (
            <button
              className={'textBtn bulkBtn ' + (bulk ? 'highlight' : '')}
              onClick={() => {
                setBulk(!bulk)
                setSelected([])
              }}
            >
              <ListChecks size={15} />
              {bulk ? '선택 취소' : '선택'}
            </button>
          )}
          <Dropdown
            className="sort"
            button={
              <>
                <ArrowUpDown size={15} />
                <span>{sorts[sort]}</span>
              </>
            }
          >
            {(close) => (
              <div className="optionList">
                {Object.entries(sorts)
                  .filter(([key]) => !STATIC_MODE || key !== 'local')
                  .map(([key, value]) => (
                    <button
                      className={'option ' + (sort === key ? 'highlight' : '')}
                      key={key}
                      onClick={() => {
                        setPage(0)
                        setSort(key)
                        close()
                      }}
                    >
                      {value}
                      {sort === key && <Check size={15} />}
                    </button>
                  ))}
              </div>
            )}
          </Dropdown>
          <label className="density" title="썸네일 크기">
            <Grid2x2 size={14} />
            <input
              type="range"
              min="1"
              max="5"
              step="1"
              aria-label="썸네일 크기"
              value={density}
              onChange={(e) => {
                setDensity(e.target.value)
                localStorage.setItem('ca-size', e.target.value)
              }}
            />
          </label>
        </div>
        {!!chips.length && (
          <div className="activeFilters" aria-label="적용 중인 필터">
            {chips.map(([field, key]) => (
              <button key={field + key} onClick={() => removeFilter(field, key)}>
                {nameFor(config, field, key)} <X size={12} />
              </button>
            ))}
            <button onClick={() => update({})}>모두 지우기</button>
          </div>
        )}
        {bulk && !STATIC_MODE && (
          <div className="bulkRow">
            <button
              className="textBtn"
              onClick={() =>
                setSelected(
                  selected.length === data?.items.length ? [] : (data?.items.map((v) => v.youtube_id) ?? [])
                )
              }
            >
              <span className="check">{selected.length === data?.items.length && <Check size={12} />}</span>
              이 페이지 전체
            </button>
            <b>{selected.length}개 선택</b>
            <span className="spacer" />
            <button className="textBtn" disabled={!selected.length} onClick={() => setEditing(true)}>
              <Pencil size={14} />
              일괄 편집
            </button>
            <button
              className="primary"
              disabled={!selected.length || !!pending.length}
              onClick={() => void download(selected)}
            >
              <Download size={15} />
              다운로드
            </button>
          </div>
        )}
        <div className="scroll" ref={container}>
          <div className="content">
            {error ? (
              <div className="empty">
                <CircleAlert />
                {error}
                <button className="secondary" onClick={refresh}>
                  다시 시도
                </button>
              </div>
            ) : !data ? (
              <Loading />
            ) : !data.total ? (
              <div className="empty noResults">
                {stats?.total ? <SearchX /> : <Inbox />}
                <b>
                  {data.colors && data.colors.processed < data.colors.total
                    ? '색상 분석 중입니다.'
                    : shots
                      ? '조건에 맞는 샷이 없습니다.'
                      : stats?.total
                        ? '조건에 맞는 영상이 없습니다.'
                        : '수집된 영상이 없습니다.'}
                </b>
                {shots && (
                  <p>
                    {chips.length || q
                      ? '필터나 검색어를 변경해 보세요.'
                      : '영상을 다운로드한 뒤 샷을 분석하면 여기에 표시됩니다.'}
                  </p>
                )}
                {stats?.total ? (
                  <button
                    className="secondary"
                    onClick={() => {
                      go('total')
                      changeLayout(layout, false)
                    }}
                  >
                    <RotateCcw size={15} />
                    전체 영상 보기
                  </button>
                ) : (
                  <button className="primary" onClick={() => setTask('index')}>
                    <Plus size={17} />
                    영상 수집
                  </button>
                )}
              </div>
            ) : (
              <>
                <section
                  className={'cards ' + (wall ? 'wallLayout' : 'gridLayout') + ' size' + density}
                  aria-busy={loading}
                >
                  {data.items.map((v) => (
                    <VideoCard
                      key={cardKey(v)}
                      video={v}
                      wall={wall}
                      blocked={!!(player || task || editing || mobile)}
                      pin={() => void pin(v)}
                      game={
                        config.games.find((g) => g.id === v.game) ?? {
                          id: v.game,
                          name: v.game,
                          english: v.game,
                          avatar: '',
                        }
                      }
                      config={config}
                      open={() => openEntry(v)}
                      download={() => void download([v.youtube_id])}
                      queued={queued(v)}
                      checking={bulk}
                      chosen={selected.includes(v.youtube_id)}
                      choose={() => check(v.youtube_id)}
                    />
                  ))}
                </section>
                <Pager page={page} total={data.total} to={setPage} />
              </>
            )}
          </div>
        </div>
      </main>
      {task === 'index' && (
        <IndexDialog
          config={config}
          game={singleGame?.id}
          close={() => setTask(null)}
          notify={notify}
          queued={() => {
            refresh()
            setTask('queue')
          }}
        />
      )}
      {task === 'queue' && (
        <QueueDrawer
          queue={queue}
          close={() => setTask(null)}
          refresh={refresh}
          notify={notify}
          open={(id) => {
            setTask(null)
            setShotIndex(undefined)
            const url = new URL(location.href)
            url.searchParams.set('v', id)
            history.replaceState(null, '', url)
            setPlayer(id)
          }}
        />
      )}
      {editing && (
        <EditDialog
          ids={selected}
          config={config}
          notify={notify}
          onClose={() => setEditing(false)}
          saved={() => {
            setBulk(false)
            setSelected([])
            refresh()
          }}
        />
      )}
      {player && (
        <Player
          key={player + ':' + shotIndex}
          fromShot={shotIndex !== undefined}
          id={player}
          {...{ config, queue, refresh, notify }}
          close={closePlayer}
          initialTab={
            showMarks || scope === 'bookmarked' ? 'marks' : scope === 'clipped' ? 'clips' : 'info'
          }
          hasPrev={canBrowse && data.offset + position > 0}
          hasNext={canBrowse && data.offset + position + 1 < data.total}
          move={moveVideo}
        />
      )}
      {toast && (
        <div role="status" className={'toast ' + (toast.bad ? 'bad' : '')}>
          {toast.bad ? <CircleAlert size={18} /> : <CircleCheck size={18} />}
          {toast.message}
          <IconButton label="알림 닫기" onClick={() => setToast(undefined)}>
            <X size={14} />
          </IconButton>
        </div>
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
