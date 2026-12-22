import { STATIC_MODE, staticRequest } from './staticApi'

export { STATIC_MODE }
export type Dict<T = string> = Record<string, T>
export type Game = { id: string; name: string; english: string; avatar: string }
export type Source = {
  id: string
  game: string
  locale: string
  name: string
  tier: string
  playlist: string
  query: string
  url: string
}
export type Config = {
  games: Game[]
  categories: Dict
  subtypes: Dict<string[]>
  tags: Dict
  sources: Source[]
  aliases: Dict<Dict<string[]>>
  gameAliases?: Dict<string[]>
}
export type Stats = {
  games: Dict<number>
  total: number
  downloaded: number
  bookmarked: number
  clipped: number
  clips: number
  free: number
}
export type Video = {
  youtube_id: string
  title: string
  game: string
  url: string
  category: string
  sub_type: string
  version: string | null
  source_id: string
  source_tier: string
  channel: string
  locale: string
  release_date: string | null
  duration_sec: number | null
  characters: string[]
  tags: string[]
  method: string
  downloaded_path: string | null
  downloaded_at?: string | null
  added_at?: string | null
  shot_count: number
  shot_path: string | null
  width: number | null
  height: number | null
  fps: number | null
  queue_state?: string
  bookmark_count?: number
  clip_count?: number
  shot?: Shot & { scan_id?: string; palette: string[]; marked: boolean }
}
export type Mark = { id: number; seconds: number; note: string }
export type Clip = {
  id: number
  start_sec: number
  end_sec: number
  mode: string
  duration_sec: number
  path: string
}
export type Detail = Video & { bookmarks: Mark[]; clips: Clip[]; sources: string[]; wiki: string | null }
export type Shot = {
  index: number
  time_sec: number
  end_sec: number
  file: string
  scene_score?: number | null
}
export type Manifest = {
  shots: Shot[]
  sheets: string[]
  total: number
  threshold: number | null
  scan_id?: string
  offset: number
}
export type State = 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
export type Job = {
  id: number
  kind: 'download' | 'index' | 'shots' | 'clip'
  youtube_id: string | null
  title: string | null
  game: string | null
  state: State
  attempts: number
  progress: number
  stage: string
  error: string | null
  created_at: string
  updated_at: string
  params: { sources?: string[] }
  result: { id?: number; shot_count?: number; accepted?: number } | null
}
export type Queue = {
  paused: boolean
  rate_limit_job?: number | null
  counts: Partial<Record<State, number>>
  items: Job[]
}
export type Facets = Dict<Dict<number>>
export type ColorProgress = { total: number; processed: number }
export type Page = {
  total: number
  items: Video[]
  offset: number
  limit: number
  facets: Facets
  colors?: ColorProgress
}
export type Filter =
  'game' | 'category' | 'sub_type' | 'character' | 'source_tier' | 'tag' | 'locale' | 'downloaded' | 'tone'
export type Filtering = Partial<Record<Filter, string[]>>
export type Scope = 'total' | 'downloaded' | 'bookmarked' | 'clipped'
export type Notify = (message: string, bad?: boolean) => void
export type Task = 'queue' | 'index' | null
export const fmt = (n: number) => n.toLocaleString('ko-KR')
export const tiers: Dict = { official: '공식', curated_cutscene_rip: '커뮤니티' }
export const regions: Dict = { KR: '한국어', EN: '영어', JP: '일본어', CN: '중국어' }
export const subtypes: Dict = {
  execution: '처형 모션',
  enhanced_skill: '강화 스킬',
  battle_intro: '전투 진입 연출',
  compilation: '모음',
  resonance_liberation: '공명해방',
  elemental_burst: '원소폭발',
  finisher: '필살기',
  forte: '공명 회로',
  ex_skill: 'EX 스킬',
  chain_combo: '연계기 · 콤보',
  skill_motion: '스킬 모션',
  boss_fight: '보스전',
  moveset: '전투 모션',
  gameplay: '인게임 실기',
  main_story: '메인 스토리',
  side_story: '서브 스토리',
  in_game: '인게임 컷신',
  short_2d: '2D 단편',
  short_3d: '3D 단편',
  special_film: '스페셜 필름',
  animated_short: '애니메이션',
  outfit: '의상 PV',
  episode: '에피소드',
  teaser: '티저',
  demo: '캐릭터 시연',
  trailer: '트레일러',
  beta: 'CBT',
  launch: '출시',
  update: '버전 업데이트',
  reveal: '첫 공개',
  story_promo: '스토리 PV',
  promotional: '프로모션',
  boss_cinematic: '보스 연출',
  phase_transition: '페이즈 전환',
  world_mechanism: '맵 기믹',
  collaboration: '콜라보',
  event: '이벤트',
  special_video: '특별 영상',
}
export const scopes: Record<Scope, string> = {
  total: '전체 영상',
  downloaded: '다운로드',
  bookmarked: '북마크',
  clipped: '내 클립',
}
export const sorts: Dict = {
  discover: '게임 혼합순',
  recent: '최근 공개순',
  added: '최근 수집순',
  local: '다운로드순',
  short: '짧은 영상순',
  duration: '긴 영상순',
  title: '제목순',
}
export const labels: Record<Filter, string> = {
  game: '게임',
  category: '카테고리',
  sub_type: '하위 유형',
  character: '캐릭터',
  source_tier: '출처',
  tag: '연출 태그',
  locale: '언어',
  downloaded: '보관 상태',
  tone: '색상 · 톤',
}
export const tones: Dict<[string, string]> = {
  red: ['빨강', '#c05953'],
  orange: ['주황', '#da8956'],
  yellow: ['노랑', '#d4b964'],
  green: ['초록', '#77a776'],
  cyan: ['청록', '#60b6bb'],
  blue: ['파랑', '#5a83c0'],
  violet: ['보라', '#9773bc'],
  pink: ['분홍', '#c77594'],
  warm: ['웜 톤', '#ce9677'],
  cool: ['쿨 톤', '#7b9bc5'],
  neutral: ['무채색', '#99999d'],
  dark: ['어두움', '#303036'],
  mid: ['중간', '#83838b'],
  light: ['밝음', '#e4e4e7'],
}
export function nameFor(config: Config, field: Filter, key: string) {
  if (field === 'tone') return tones[key]?.[0] ?? key
  if (field === 'game') return config.games.find((g) => g.id === key)?.name || key
  if (field === 'category') return config.categories[key] || key
  if (field === 'sub_type') return subtypes[key] || key
  if (field === 'tag') return config.tags[key] || key
  if (field === 'locale') return regions[key] || key
  if (field === 'source_tier') return tiers[key] || key
  if (field === 'downloaded') return key === '1' ? '다운로드 완료' : '미다운로드'
  return key
}
export function time(value: number | null, fine = false) {
  if (value == null || !Number.isFinite(value)) return '—'
  const t = Math.max(0, fine ? Math.round(value * 1000) : Math.round(value) * 1000)
  const pad = (n: number) => String(n).padStart(2, '0')
  const hour = Math.floor(t / 3600000)
  return (
    (hour ? hour + ':' : '') +
    pad(Math.floor(t / 60000) % 60) +
    ':' +
    pad(Math.floor(t / 1000) % 60) +
    (fine ? '.' + String(t % 1000).padStart(3, '0') : '')
  )
}
export const toggle = (list: string[], id: string) =>
  list.includes(id) ? list.filter((x) => x !== id) : [...list, id]
// The static catalog has no media cache, so posters come straight from YouTube's thumbnail host.
export const poster = (id: string) =>
  STATIC_MODE ? 'https://i.ytimg.com/vi/' + id + '/hqdefault.jpg' : '/api/videos/' + id + '/poster'
export const posterFallback = (id: string) =>
  STATIC_MODE ? 'https://i.ytimg.com/vi/' + id + '/mqdefault.jpg' : null
export const cardKey = (v: Video) => v.youtube_id + (v.shot ? ':' + v.shot.index : '')
export const shotImage = (id: string, shot: Shot, scan?: string) =>
  '/api/videos/' + id + '/shots/' + shot.file + '?scan=' + (scan ?? '')
export const message = (e: unknown) => (e instanceof Error ? e.message : String(e))
export async function request<T>(
  path: string,
  body?: unknown,
  method?: string,
  signal?: AbortSignal
): Promise<T> {
  if (STATIC_MODE) return staticRequest<T>(path, body, method, signal)
  const r = await fetch('/api/' + path, {
    method: method ?? (body !== undefined ? 'POST' : 'GET'),
    signal,
    ...(body !== undefined
      ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
      : {}),
  })
  if (!r.ok) {
    const detail = await r
      .json()
      .then((x) => x.detail)
      .catch(() => null)
    throw new Error(typeof detail === 'string' ? detail : '처리할 수 없는 요청입니다. (' + r.status + ')')
  }
  return r.json()
}
export const emptyQueue: Queue = { paused: false, counts: {}, items: [] }
export const activeCount = (q: Queue) => (q.counts.running ?? 0) + (q.counts.queued ?? 0)
