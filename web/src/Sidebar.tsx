import { useRef, useState, type ReactNode } from 'react'
import {
  Bookmark,
  Check,
  ChevronDown,
  Clapperboard,
  FileDown,
  FolderDown,
  Globe2,
  HardDrive,
  Images,
  Layers,
  Palette,
  PanelLeftClose,
  Plus,
  Radio,
  RotateCcw,
  Scissors,
  Search,
  Tags,
  UserRound,
  X,
} from 'lucide-react'
import {
  type ColorProgress,
  type Config,
  type Facets,
  type Filter,
  type Filtering,
  type Scope,
  type Stats,
  fmt,
  labels,
  nameFor,
  regions,
  scopes,
  STATIC_MODE,
  tiers,
  toggle,
  tones,
} from './api'
import { Avatar, IconButton } from './ui'

const nav = { total: Clapperboard, bookmarked: Bookmark, clipped: Scissors }
const icons = {
  game: Images,
  category: Layers,
  sub_type: Layers,
  character: UserRound,
  tag: Tags,
  tone: Palette,
  source_tier: Radio,
  locale: Globe2,
  downloaded: FolderDown,
}

function Group({
  field,
  selected,
  children,
  onToggle,
  open,
  count,
}: {
  field: Filter
  selected: string[]
  children: ReactNode
  onToggle: () => void
  open: boolean
  count: number
}) {
  const Icon = icons[field]
  const section = useRef<HTMLElement>(null)
  return (
    <section
      ref={section}
      className={'facet ' + field + (selected.length ? ' filtered' : '')}
      aria-label={labels[field]}
    >
      <button
        className="facetHeading"
        onClick={() => {
          onToggle()
          if (!open) requestAnimationFrame(() => section.current?.scrollIntoView({ block: 'nearest' }))
        }}
        aria-label={labels[field]}
        aria-expanded={open}
      >
        <Icon size={15} />
        <span>{labels[field]}</span>
        {selected.length ? <b>{selected.length}</b> : !open && <small>{fmt(count)}</small>}
        <ChevronDown size={13} />
      </button>
      {open && children}
    </section>
  )
}
function Options({
  config,
  field,
  values,
  filters,
  facets,
  pick,
  colors,
  shots,
}: {
  config: Config
  field: Filter
  values: string[]
  filters: Filtering
  facets: Facets
  pick: (key: string) => void
  colors?: ColorProgress
  shots: boolean
}) {
  const [q, setQ] = useState('')
  const names = filters.game?.length ? filters.game : Object.keys(config.aliases)
  const needle = q.trim().normalize('NFKC').toLowerCase()
  const candidates = !needle
    ? values
    : values.filter((key) => {
        const aliases = field === 'character' ? names.flatMap((g) => config.aliases[g]?.[key] ?? []) : []
        return [key, nameFor(config, field, key), ...aliases].some((v) =>
          v.normalize('NFKC').toLowerCase().includes(needle)
        )
      })
  const selected = filters[field] ?? []
  const searching = field === 'character' || field === 'tag' || (values.length > 9 && field !== 'tone')
  return (
    <>
      {searching && (
        <label className="popSearch">
          <Search size={14} />
          <input
            value={q}
            placeholder={field === 'character' ? '다국어 이름 검색' : '목록에서 검색'}
            onChange={(e) => setQ(e.target.value)}
          />
          {q && (
            <IconButton label="목록 검색 지우기" onClick={() => setQ('')}>
              <X size={13} />
            </IconButton>
          )}
        </label>
      )}
      {field === 'tone' && (
        <p className="colorStatus" role="status">
          {shots ? '샷 키프레임' : '캐시된 썸네일'}{' '}
          {colors
            ? colors.processed < colors.total
              ? fmt(colors.processed) + ' / ' + fmt(colors.total) + ' 분석 중'
              : fmt(colors.total) + '개 기준'
            : '분석 중'}
        </p>
      )}
      <div className="facetOptions" role="group" aria-label={labels[field] + ' 선택'}>
        {candidates.map((key) => {
          const active = selected.includes(key)
          const name = nameFor(config, field, key)
          const count = facets[field]?.[key] ?? 0
          return (
            <button
              type="button"
              key={key}
              role="checkbox"
              aria-checked={active}
              className={'option ' + (active ? 'selected' : '')}
              onClick={() => pick(key)}
              title={name + ' · ' + fmt(count) + (shots ? '샷' : '개')}
            >
              {field === 'tone' ? (
                <span className="swatch" style={{ background: tones[key]?.[1] }}>
                  {active && <Check size={11} />}
                </span>
              ) : (
                <span className="check">{active && <Check size={11} />}</span>
              )}
              <span className="ellipsis">{name}</span>
              <small>{field === 'tone' && !colors ? '—' : fmt(count)}</small>
            </button>
          )
        })}
        {!candidates.length && <p className="muted hint">일치하는 항목이 없습니다.</p>}
      </div>
      {field === 'tag' && <p className="facetHint">선택한 태그를 모두 포함</p>}
    </>
  )
}

type Props = {
  config: Config
  scope: Scope
  filters: Filtering
  stats: Stats | null
  facets: Facets
  go: (key: Scope) => void
  set: (value: Filtering) => void
  collapse: () => void
  hide: () => void
  analyze: boolean
  onAnalyze: (enabled: boolean) => void
  colors?: ColorProgress
  shots: boolean
  reset: () => void
}

export default function Sidebar({
  config,
  scope,
  filters,
  stats,
  facets,
  go,
  set,
  collapse,
  hide,
  analyze,
  onAnalyze,
  colors,
  shots,
  reset,
}: Props) {
  const [opened, setOpened] = useState(() =>
    matchMedia('(min-width:961px) and (min-height:880px)').matches ? ['game', 'category'] : ['game']
  )
  const [multi, setMulti] = useState(false)
  const options: Partial<Record<Filter, string[]>> = {
    category: Object.keys(config.categories),
    source_tier: Object.keys(tiers),
    locale: [...new Set([...Object.keys(regions), ...config.sources.map((s) => s.locale)])],
    downloaded: ['1', '0'],
    tag: [...new Set([...Object.keys(facets.tag ?? {}), ...Object.keys(config.tags)])],
    sub_type: [...new Set((filters.category || []).flatMap((c) => config.subtypes[c] ?? []))],
    tone: Object.keys(tones),
  }
  const fields: Filter[] = STATIC_MODE
    ? ['category', 'character', 'tag', 'source_tier', 'locale']
    : ['category', 'character', 'tag', 'tone', 'source_tier', 'locale', 'downloaded']
  if (filters.category?.length) fields.splice(1, 0, 'sub_type')
  const pick = (field: Filter, key: string, replace = false) => {
    const next = { ...filters }
    const current = filters[field] ?? []
    next[field] =
      replace || field === 'downloaded'
        ? current.length === 1 && current[0] === key
          ? []
          : [key]
        : toggle(current, key)
    if (field === 'category') delete next.sub_type
    if (field === 'source_tier' && next[field]?.length === 2) delete next[field]
    if (!next[field]?.length) delete next[field]
    set(next)
    if (field === 'game' && replace) hide()
  }
  const local = filters.downloaded?.[0] === '1'
  const games = filters.game ?? []
  const selected = Object.values(filters).flat().length
  return (
    <aside className="sidebar" aria-label="라이브러리 필터">
      <div className="brandRow">
        <button className="brand" onClick={reset} title="CutAtlas">
          <img src={import.meta.env.BASE_URL + 'mark.svg'} alt="" />
          CutAtlas
        </button>
        <IconButton className="collapseBtn" label="사이드바 접기" onClick={collapse}>
          <PanelLeftClose size={16} />
        </IconButton>
        <IconButton label="메뉴 닫기" className="mobileBtn" onClick={hide}>
          <X size={19} />
        </IconButton>
      </div>
      <div className="sideScroll">
        <nav className="navigation" aria-label="라이브러리">
          {(Object.keys(nav) as (keyof typeof nav)[])
            .filter((key) => !STATIC_MODE || key === 'total')
            .map((key) => {
              const Glyph = nav[key]
              return (
                <button
                  key={key}
                  className={'navRow ' + (scope === key ? 'selected' : '')}
                  aria-pressed={scope === key}
                  onClick={() => go(key)}
                >
                  <Glyph size={16} />
                  <span>{scopes[key]}</span>
                  <small>{stats ? fmt(stats[key]) : '—'}</small>
                </button>
              )
            })}
          {!STATIC_MODE && (
            <button
              className="navRow localOnly"
              role="switch"
              aria-checked={local}
              title="다운로드된 영상만 보기"
              aria-label="로컬 전용"
              onClick={() => pick('downloaded', '1')}
            >
              <HardDrive size={16} />
              <span>로컬 전용</span>
              <small>
                {fmt(facets.downloaded?.['1'] ?? 0)}
                {shots ? ' 샷' : ''}
              </small>
              <span className="switch" />
            </button>
          )}
        </nav>
        <div className="railTools">
          <span>필터 {selected > 0 && <b>{selected}</b>}</span>
          <button className="textBtn" aria-label="필터 초기화" onClick={() => set({})} disabled={!selected}>
            <RotateCcw size={12} /> 초기화
          </button>
        </div>
        <section className="facet games" aria-label="게임">
          <div className="gamesHead">
            <button
              className="facetHeading"
              aria-label="게임"
              aria-expanded={opened.includes('game')}
              onClick={() => setOpened(toggle(opened, 'game'))}
            >
              <Images size={15} />
              게임{games.length > 0 && <b>{games.length}</b>}
              <ChevronDown size={13} />
            </button>
            <button
              className="multi"
              title="여러 게임 선택"
              aria-pressed={multi}
              onClick={() => setMulti(!multi)}
            >
              {multi ? <Check size={11} /> : <Plus size={11} />}다중 선택
            </button>
          </div>
          {opened.includes('game') && (
            <div className="gameList">
              {config.games.map((g) => (
                <button
                  key={g.id}
                  className={'navRow gameRow ' + (games.includes(g.id) ? 'selected' : '')}
                  aria-pressed={games.includes(g.id)}
                  onClick={(e) => pick('game', g.id, !(multi || e.ctrlKey || e.metaKey || e.shiftKey))}
                  title={g.name + ' · Ctrl 클릭으로 여러 게임 선택'}
                >
                  <Avatar game={g} />
                  <span className="ellipsis">{g.name}</span>
                  <small>{fmt(facets.game?.[g.id] ?? 0)}</small>
                </button>
              ))}
            </div>
          )}
        </section>
        {fields.map((field) => {
          const active = filters[field] ?? []
          const values = [...new Set([...(options[field] ?? Object.keys(facets[field] ?? {})), ...active])]
          const open = field === 'tone' ? analyze : opened.includes(field)
          return (
            <Group
              field={field}
              key={field}
              selected={active}
              open={open}
              count={values.length}
              onToggle={() => (field === 'tone' ? onAnalyze(!open) : setOpened(toggle(opened, field)))}
            >
              <Options
                {...{ config, field, values, filters, facets, colors, shots }}
                pick={(k) => pick(field, k)}
              />
            </Group>
          )
        })}
      </div>
      <button className="mobileApply primary" onClick={hide}>
        결과 보기
      </button>
      <div className="storage">
        <HardDrive size={15} />
        <span>
          {STATIC_MODE ? (
            stats ? (
              <>
                <b>{fmt(stats.total)}</b> 정적 카탈로그
              </>
            ) : (
              '연결 중'
            )
          ) : stats ? (
            <>
              <b>{(stats.free / 1024 ** 3).toFixed(1)} GB</b> 여유
            </>
          ) : (
            '연결 중'
          )}
        </span>
        <a
          className="iconBtn"
          href={STATIC_MODE ? import.meta.env.BASE_URL + 'catalog.json' : '/api/catalog'}
          download={STATIC_MODE ? 'catalog.json' : undefined}
          title="catalog.json 내보내기"
          aria-label="카탈로그 내보내기"
        >
          <FileDown size={15} />
        </a>
      </div>
    </aside>
  )
}
