import { useEffect, useRef, useState, type MouseEvent } from 'react'
import {
  ArrowUpRight,
  Bookmark,
  Check,
  CircleCheck,
  Download,
  Ellipsis,
  Film,
  LoaderCircle,
  Scissors,
  VolumeX,
  X,
} from 'lucide-react'
import {
  type Video,
  type Config,
  type Game,
  type Notify,
  cardKey,
  fmt,
  poster,
  posterFallback,
  regions,
  shotImage,
  STATIC_MODE,
  tiers,
  time,
} from './api'
import { IconButton, Tier } from './ui'

function ink(hex: string) {
  const value = parseInt(hex.slice(1), 16)
  const rgb = [value >> 16, (value >> 8) & 255, value & 255]
  const [r, g, b] = rgb.map((n) => (n <= 10 ? n / 3294.6 : ((n / 255 + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.18 ? '#09090b' : '#ffffff'
}

export function PaletteBar({ colors, notify }: { colors: string[]; notify?: Notify }) {
  const copy = async (hex: string) => {
    try {
      await navigator.clipboard.writeText(hex)
      notify?.(hex + ' 복사됨')
    } catch {
      window.prompt('HEX 색상 코드', hex)
    }
  }
  return (
    <span aria-label="대표 색상" className="palette">
      {colors.map((hex, i) => {
        const style = { backgroundColor: hex, color: ink(hex) }
        return notify ? (
          <button
            key={i}
            style={style}
            aria-label={hex + ' 복사'}
            title={hex + ' 복사'}
            onClick={() => void copy(hex)}
          >
            {hex}
          </button>
        ) : (
          <span style={style} key={i} title={hex}>
            <span>{hex}</span>
          </span>
        )
      })}
    </span>
  )
}

function Preview({ item, active }: { item: Video; active: boolean }) {
  const ref = useRef<HTMLVideoElement>(null)
  const [mounted, setMounted] = useState(false)
  const [ready, setReady] = useState(false)
  const start = item.shot?.time_sec ?? 0
  const end = item.shot?.end_sec
  const src = '/api/videos/' + item.youtube_id + '/media' + (start ? '#t=' + start : '')
  useEffect(() => {
    // Start only after a deliberate hover. Pause immediately, keep the last frame just for fade-out.
    if (active === mounted) return
    const delay = window.setTimeout(
      () => {
        setMounted(active)
        if (!active) setReady(false)
      },
      active ? 110 : 200
    )
    return () => clearTimeout(delay)
  }, [active, mounted])
  useEffect(() => {
    const video = ref.current
    if (!video || !mounted) return
    return () => {
      video.pause()
      video.removeAttribute('src')
      video.load()
    }
  }, [mounted])
  useEffect(() => {
    const video = ref.current
    if (!video || !active || !mounted) return
    let frame = 0
    let disposed = false
    const play = () => {
      void video.play().catch(() => {
        if (!disposed) setReady(false)
      })
    }
    const repeat = () => {
      if (end && !video.seeking && video.readyState >= 2 && (video.currentTime >= end || video.ended)) {
        video.currentTime = start
        if (video.paused) play()
      }
      if (!disposed) frame = requestAnimationFrame(repeat)
    }
    video.muted = true
    play()
    if (end) repeat()
    return () => {
      disposed = true
      cancelAnimationFrame(frame)
      video.pause()
    }
  }, [mounted, active, start, end])
  if (!mounted) return null
  return (
    <video
      ref={ref}
      className={'preview ' + (ready && active ? 'visible' : '')}
      aria-hidden="true"
      src={src}
      playsInline
      muted
      loop={!end}
      autoPlay={active}
      preload="none"
      disablePictureInPicture
      tabIndex={-1}
      onPlaying={() => setReady(true)}
      onError={() => setReady(false)}
    />
  )
}

type CardProps = {
  video: Video
  config: Config
  game: Game
  open: () => void
  download: () => void
  pin: () => void
  queued: boolean
  checking: boolean
  chosen: boolean
  choose: () => void
  wall: boolean
  blocked: boolean
}
export function VideoCard({
  video: v,
  config,
  game,
  open,
  download,
  pin,
  queued,
  checking,
  chosen,
  choose,
  wall,
  blocked,
}: CardProps) {
  const [error, setError] = useState(false)
  const [hover, setHover] = useState(false)
  const [more, setMore] = useState(false)
  const local = !!v.downloaded_path
  const shot = v.shot
  const marked = shot ? shot.marked : !!v.bookmark_count
  const thumb = shot ? shotImage(v.youtube_id, shot, shot.scan_id) : poster(v.youtube_id)
  useEffect(() => setError(false), [thumb])
  useEffect(() => {
    if (blocked || checking) {
      setMore(false)
      setHover(false)
    }
  }, [blocked, checking])
  const tile = useRef<HTMLElement>(null)
  useEffect(() => {
    if (!hover && !more) return
    const cancel = () => {
      setHover(false)
      setMore(false)
    }
    const outside = (e: PointerEvent) => {
      if (!tile.current?.contains(e.target as Node)) cancel()
    }
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) cancel()
    })
    observer.observe(tile.current!)
    window.addEventListener('blur', cancel)
    document.addEventListener('visibilitychange', cancel)
    document.addEventListener('pointerdown', outside)
    return () => {
      observer.disconnect()
      window.removeEventListener('blur', cancel)
      document.removeEventListener('visibilitychange', cancel)
      document.removeEventListener('pointerdown', outside)
    }
  }, [hover, more])
  function activate(e: MouseEvent) {
    if (!shot && (checking || e.ctrlKey || e.metaKey)) choose()
    else open()
  }
  const overlay = wall ? (
    <>
      <span className="wallInfo">
        <span className="wallCaption">
          <span className="gameBadge">{game.name}</span>
          {shot && <span className="shotIdx">#{String(shot.index).padStart(3, '0')}</span>}
          <span className="duration">{time(shot?.time_sec ?? v.duration_sec, !!shot)}</span>
        </span>
        <span className="cardTitle">{v.title}</span>
      </span>
      {shot && <PaletteBar colors={shot.palette} />}
    </>
  ) : (
    <>
      <span className="duration">
        <span className="cardLocale" title={regions[v.locale] ?? v.locale}>
          {v.locale}
        </span>
        {time(v.duration_sec)}
      </span>
      <span className="badges">
        {local && (
          <span>
            <CircleCheck size={12} />
            {fmt(v.shot_count)} 샷
          </span>
        )}
        {!!v.bookmark_count && (
          <span>
            <Bookmark size={11} fill="currentColor" />
            {fmt(v.bookmark_count)}
          </span>
        )}
        {!!v.clip_count && (
          <span>
            <Scissors size={11} />
            {fmt(v.clip_count)}
          </span>
        )}
      </span>
    </>
  )
  return (
    <article
      ref={tile}
      data-video-id={v.youtube_id}
      data-card-key={cardKey(v)}
      data-shot-index={shot?.index}
      className={['card', chosen && 'chosen', checking && 'checking', more && 'reveal', shot && 'shotTile']
        .filter(Boolean)
        .join(' ')}
      onPointerEnter={(e) => {
        if (e.pointerType === 'mouse' && !blocked) setHover(true)
      }}
      onPointerLeave={() => setHover(false)}
      onPointerCancel={() => setHover(false)}
    >
      <button
        className="cardMain"
        onClick={activate}
        aria-label={shot ? v.title + ' · ' + shot.index + '번 샷 ' + time(shot.time_sec, true) : v.title}
        aria-pressed={checking ? chosen : undefined}
        aria-description={[
          game.name,
          config.categories[v.category],
          tiers[v.source_tier],
          time(v.duration_sec),
          local ? '로컬 보관' : '미다운로드',
        ].join(' · ')}
      >
        <span className="poster">
          {error ? (
            <span className="noPoster">
              <Film size={22} />
              {game.name}
            </span>
          ) : (
            <img
              src={thumb}
              loading="lazy"
              decoding="async"
              onError={(e) => {
                const fallback = posterFallback(v.youtube_id)
                if (fallback && e.currentTarget.getAttribute('src') !== fallback) {
                  e.currentTarget.src = fallback
                  return
                }
                setError(true)
              }}
              alt=""
            />
          )}
          {local && !blocked && !checking && <Preview item={v} active={hover} />}
          {overlay}
        </span>
        {!wall && (
          <span className="cardDetails">
            <span className="cardTitle" title={v.title}>
              {v.title}
            </span>
            <span className="cardMeta">
              <span className="metaGame ellipsis" title={game.name}>
                {game.name}
              </span>
              <i />
              <span>{config.categories[v.category]}</span>
              <Tier value={v.source_tier} />
            </span>
          </span>
        )}
      </button>
      {checking ? (
        <button className="cardCheck" aria-label={chosen ? '선택 해제' : '영상 선택'} onClick={choose}>
          {chosen && <Check size={15} />}
        </button>
      ) : (
        <>
          <div className="quickActions">
            {local && (
              <span className="previewMark">
                <VolumeX size={13} />
              </span>
            )}
            {!STATIC_MODE && (
              <IconButton
                label={
                  shot
                    ? shot.marked
                      ? '샷 북마크 보기'
                      : '이 샷 북마크'
                    : marked
                      ? '북마크 보기'
                      : '영상 북마크'
                }
                onClick={pin}
              >
                <Bookmark size={15} fill={marked ? 'currentColor' : 'none'} />
              </IconButton>
            )}
            {!STATIC_MODE &&
              (local ? (
                <a
                  className="iconBtn"
                  href={'/api/videos/' + v.youtube_id + '/media?save=true'}
                  aria-label="원본 저장"
                  title="원본 저장"
                >
                  <Download size={15} />
                </a>
              ) : (
                <IconButton
                  label={queued ? '다운로드 대기 중' : '다운로드 대기열에 추가'}
                  className="cardAction"
                  disabled={queued}
                  onClick={download}
                >
                  {queued ? <LoaderCircle size={16} className="spin" /> : <Download size={16} />}
                </IconButton>
              ))}
            <IconButton
              label={shot ? '이 시각에서 열기' : local ? '샷 ' + v.shot_count + '개 보기' : '영상 열기'}
              onClick={open}
            >
              <ArrowUpRight size={17} />
            </IconButton>
          </div>
          <IconButton
            className="moreActions"
            label={more ? '빠른 작업 닫기' : '빠른 작업 열기'}
            onClick={() => setMore(!more)}
          >
            {more ? <X size={16} /> : <Ellipsis size={16} />}
          </IconButton>
        </>
      )}
    </article>
  )
}
