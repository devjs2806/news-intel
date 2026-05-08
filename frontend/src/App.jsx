import { useEffect, useMemo, useState } from 'react'

// Use relative URL — works both in dev (Vite proxy) and in prod (FastAPI mounts dist).
const API_BASE = ''

// ---------- Helpers ---------------------------------------------------------

function formatDate(s) {
  if (!s) return ''
  try {
    const d = new Date(s.replace(' ', 'T'))
    if (Number.isNaN(d.getTime())) return s
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
  } catch { return s }
}

function timeAgo(s) {
  if (!s) return ''
  const d = new Date(s.replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return ''
  const diff = (Date.now() - d.getTime()) / 1000
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.floor(diff/60)}m ago`
  if (diff < 86400) return `${Math.floor(diff/3600)}h ago`
  if (diff < 604800) return `${Math.floor(diff/86400)}d ago`
  return formatDate(s)
}

const SENTIMENT_STYLE = {
  positive: { bg: 'bg-positive', label: 'Positive', dot: 'bg-positive' },
  negative: { bg: 'bg-negative', label: 'Negative', dot: 'bg-negative' },
  neutral:  { bg: 'bg-neutral',  label: 'Neutral',  dot: 'bg-neutral' },
}

// ---------- Components ------------------------------------------------------

function Masthead({ stats }) {
  const today = new Date().toLocaleDateString(undefined, {
    weekday: 'long', year: 'numeric', month: 'long', day: 'numeric'
  })
  return (
    <header className="border-b-[3px] border-ink">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-3 flex items-center justify-between text-[11px] small-caps">
        <span>Vol. I — No. 1</span>
        <span className="hidden sm:block">{today}</span>
        <span className="text-accent">AI-Augmented Edition</span>
      </div>
      <div className="border-t border-ink/30" />
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-6 sm:py-8 text-center">
        <h1 className="font-display font-black tracking-tight leading-none text-5xl sm:text-7xl lg:text-8xl">
          The Signal
        </h1>
        <p className="mt-2 text-[11px] sm:text-xs small-caps text-muted">
          A News Intelligence Daily · Filtered through machine reading
        </p>
      </div>
      <div className="border-t-[3px] border-ink" />
      {stats && (
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-2 flex flex-wrap items-center justify-between gap-x-6 gap-y-1 text-[11px] small-caps">
          <span><strong className="font-display text-base mr-1">{stats.total_processed}</strong>articles indexed</span>
          <span className="hidden sm:inline-flex items-center gap-3">
            <span className="inline-flex items-center gap-1.5"><i className="w-2 h-2 rounded-full bg-positive inline-block" />{stats.by_sentiment?.positive ?? 0} positive</span>
            <span className="inline-flex items-center gap-1.5"><i className="w-2 h-2 rounded-full bg-neutral inline-block" />{stats.by_sentiment?.neutral ?? 0} neutral</span>
            <span className="inline-flex items-center gap-1.5"><i className="w-2 h-2 rounded-full bg-negative inline-block" />{stats.by_sentiment?.negative ?? 0} negative</span>
          </span>
          <span>Powered by Llama 3.1 · NewsData.io</span>
        </div>
      )}
      <div className="border-b border-ink/30" />
    </header>
  )
}

function Filters({ filters, setFilters, stats }) {
  const sources = stats?.top_sources ?? []
  const cats = stats?.top_categories ?? []

  const setField = (k, v) => setFilters(f => ({ ...f, [k]: v, offset: 0 }))

  return (
    <div className="border-b border-ink/30 bg-paper sticky top-0 z-10 backdrop-blur-sm">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-3 flex flex-col lg:flex-row gap-3 lg:items-center">
        {/* Search */}
        <div className="flex-1 flex items-center gap-2 border border-ink/40 bg-paper px-3 py-2">
          <svg viewBox="0 0 24 24" className="w-4 h-4 shrink-0 text-muted" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="7" /><path d="m21 21-4.3-4.3" />
          </svg>
          <input
            type="text"
            placeholder="Search headlines, summaries…"
            value={filters.q}
            onChange={e => setField('q', e.target.value)}
            className="w-full bg-transparent outline-none placeholder:text-muted/70 text-sm"
          />
          {filters.q && (
            <button onClick={() => setField('q', '')} className="text-muted hover:text-ink text-xs">clear</button>
          )}
        </div>

        {/* Sentiment pills */}
        <div className="flex items-center gap-1 text-[11px] small-caps">
          {['', 'positive', 'neutral', 'negative'].map(s => (
            <button
              key={s || 'all'}
              onClick={() => setField('sentiment', s)}
              className={`px-3 py-1.5 border ${filters.sentiment === s ? 'bg-ink text-paper border-ink' : 'border-ink/30 hover:border-ink'}`}
            >
              {s || 'All'}
            </button>
          ))}
        </div>

        {/* Source select */}
        <select
          value={filters.source}
          onChange={e => setField('source', e.target.value)}
          className="border border-ink/30 bg-paper px-2 py-1.5 text-sm small-caps"
        >
          <option value="">All sources</option>
          {sources.map(s => (
            <option key={s.source_name} value={s.source_name}>{s.source_name} ({s.count})</option>
          ))}
        </select>

        {/* Sort */}
        <select
          value={filters.sort}
          onChange={e => setField('sort', e.target.value)}
          className="border border-ink/30 bg-paper px-2 py-1.5 text-sm small-caps"
        >
          <option value="date">Newest first</option>
          <option value="sentiment_desc">Most positive</option>
          <option value="sentiment_asc">Most negative</option>
        </select>
      </div>

      {/* Category strip */}
      {cats.length > 0 && (
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 pb-3 flex items-center gap-2 overflow-x-auto text-[11px] small-caps">
          <span className="text-muted shrink-0">Topics:</span>
          <button
            onClick={() => setField('category', '')}
            className={`px-2 py-1 border shrink-0 ${!filters.category ? 'bg-ink text-paper border-ink' : 'border-ink/20 hover:border-ink'}`}
          >All</button>
          {cats.slice(0, 10).map(c => {
            // category is a comma-list; show the first label
            const label = (c.category || '').split(',')[0].trim()
            const active = filters.category === label
            return (
              <button
                key={c.category}
                onClick={() => setField('category', active ? '' : label)}
                className={`px-2 py-1 border shrink-0 ${active ? 'bg-ink text-paper border-ink' : 'border-ink/20 hover:border-ink'}`}
              >
                {label}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

function SentimentBadge({ sentiment, score }) {
  const s = SENTIMENT_STYLE[sentiment] || SENTIMENT_STYLE.neutral
  return (
    <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 text-[10px] small-caps text-paper ${s.bg}`}>
      {s.label}
      {typeof score === 'number' && (
        <span className="font-mono opacity-80">{score > 0 ? '+' : ''}{score.toFixed(2)}</span>
      )}
    </span>
  )
}

function ArticleCard({ article, featured = false }) {
  const [expanded, setExpanded] = useState(false)
  const cats = (article.category || '').split(',').map(c => c.trim()).filter(Boolean)

  if (featured) {
    return (
      <article className="fade-in border-b-[3px] border-ink pb-8 mb-8 grid lg:grid-cols-5 gap-6">
        {article.image_url && (
          <div className="lg:col-span-2 aspect-[4/3] lg:aspect-auto bg-ink/5 border border-ink/20 overflow-hidden">
            <img src={article.image_url} alt="" className="w-full h-full object-cover" loading="lazy"
                 onError={e => { e.target.style.display = 'none' }} />
          </div>
        )}
        <div className={article.image_url ? 'lg:col-span-3' : 'lg:col-span-5'}>
          <div className="flex items-center gap-2 mb-2 text-[10px] small-caps text-muted">
            <span className="text-accent">{article.source_name || 'Unknown'}</span>
            <span>·</span>
            <span>{timeAgo(article.pub_date)}</span>
            {cats[0] && (<><span>·</span><span>{cats[0]}</span></>)}
          </div>
          <h2 className="font-display font-black text-3xl sm:text-4xl lg:text-5xl leading-[1.05] mb-3">
            <a href={article.link} target="_blank" rel="noreferrer" className="hover:text-accent transition-colors">
              {article.title}
            </a>
          </h2>
          <p className="font-display text-lg sm:text-xl leading-snug text-ink/80 mb-3 italic">
            {article.summary}
          </p>
          <div className="flex items-center gap-2 mb-4">
            <SentimentBadge sentiment={article.sentiment} score={article.sentiment_score} />
            <span className="text-[10px] small-caps text-muted">AI-extracted insights below</span>
          </div>
          <ol className="space-y-2 text-sm leading-relaxed">
            {(article.insights || []).slice(0, 5).map((ins, i) => (
              <li key={i} className="flex gap-3 pl-1">
                <span className="font-display font-black text-accent shrink-0 w-5">{String(i+1).padStart(2,'0')}</span>
                <span>{ins}</span>
              </li>
            ))}
          </ol>
        </div>
      </article>
    )
  }

  return (
    <article className="fade-in border-b border-ink/20 py-6 grid sm:grid-cols-12 gap-4">
      {article.image_url && (
        <div className="sm:col-span-3 aspect-[4/3] bg-ink/5 border border-ink/20 overflow-hidden">
          <img src={article.image_url} alt="" className="w-full h-full object-cover" loading="lazy"
               onError={e => { e.target.style.display = 'none' }} />
        </div>
      )}
      <div className={article.image_url ? 'sm:col-span-9' : 'sm:col-span-12'}>
        <div className="flex items-center gap-2 mb-1.5 text-[10px] small-caps text-muted">
          <span className="text-accent">{article.source_name || 'Unknown'}</span>
          <span>·</span>
          <span>{timeAgo(article.pub_date)}</span>
          <SentimentBadge sentiment={article.sentiment} score={article.sentiment_score} />
        </div>
        <h3 className="font-display font-bold text-xl sm:text-2xl leading-tight mb-2">
          <a href={article.link} target="_blank" rel="noreferrer" className="hover:text-accent transition-colors">
            {article.title}
          </a>
        </h3>
        <p className="text-sm leading-relaxed text-ink/85 mb-2">{article.summary}</p>
        <button
          onClick={() => setExpanded(e => !e)}
          className="text-[11px] small-caps text-accent hover:underline"
        >
          {expanded ? '— Hide insights' : '+ Show key insights'}
        </button>
        {expanded && (
          <ol className="mt-3 space-y-1.5 text-sm pl-1 fade-in">
            {(article.insights || []).map((ins, i) => (
              <li key={i} className="flex gap-2">
                <span className="font-mono text-accent text-xs shrink-0 mt-0.5">{String(i+1).padStart(2,'0')}</span>
                <span>{ins}</span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </article>
  )
}

function Sidebar({ stats }) {
  if (!stats) return null
  const total = stats.total_processed || 1
  const byS = stats.by_sentiment || {}
  return (
    <aside className="lg:sticky lg:top-32 space-y-6">
      <section className="border border-ink/30 p-4">
        <h4 className="font-display font-bold text-sm small-caps border-b border-ink/30 pb-2 mb-3">
          Sentiment Pulse
        </h4>
        <div className="space-y-2">
          {['positive','neutral','negative'].map(s => {
            const count = byS[s] || 0
            const pct = total ? Math.round(100 * count / total) : 0
            const style = SENTIMENT_STYLE[s]
            return (
              <div key={s} className="text-xs">
                <div className="flex justify-between mb-0.5">
                  <span className="small-caps">{style.label}</span>
                  <span className="font-mono">{count} · {pct}%</span>
                </div>
                <div className="h-1.5 bg-ink/10">
                  <div className={`h-full ${style.bg}`} style={{ width: `${pct}%` }} />
                </div>
              </div>
            )
          })}
        </div>
      </section>

      <section className="border border-ink/30 p-4">
        <h4 className="font-display font-bold text-sm small-caps border-b border-ink/30 pb-2 mb-3">
          Top Sources
        </h4>
        <ol className="space-y-1.5 text-sm">
          {(stats.top_sources || []).slice(0, 6).map((s, i) => (
            <li key={s.source_name} className="flex items-baseline gap-2">
              <span className="font-display font-black text-accent text-base w-5">{String(i+1).padStart(2,'0')}</span>
              <span className="flex-1 truncate">{s.source_name}</span>
              <span className="font-mono text-xs text-muted">{s.count}</span>
            </li>
          ))}
        </ol>
      </section>

      <section className="border-2 border-accent p-4 ink-stamp">
        <p className="font-display italic text-sm leading-snug">
          “Every headline below has been read by a machine, summarized to two
          sentences, and rated for tone. The work of a thousand interns,
          delivered before breakfast.”
        </p>
        <p className="mt-2 text-[10px] small-caps text-accent">— The Editor</p>
      </section>
    </aside>
  )
}

function Pagination({ total, limit, offset, onChange }) {
  const page = Math.floor(offset / limit) + 1
  const pages = Math.max(1, Math.ceil(total / limit))
  if (pages <= 1) return null
  return (
    <div className="flex items-center justify-between border-t border-ink/30 pt-6 mt-6 text-sm small-caps">
      <button
        onClick={() => onChange(Math.max(0, offset - limit))}
        disabled={offset === 0}
        className="px-3 py-1.5 border border-ink/40 disabled:opacity-30 hover:border-ink"
      >← Previous</button>
      <span className="text-muted">Page {page} of {pages}</span>
      <button
        onClick={() => onChange(offset + limit)}
        disabled={page >= pages}
        className="px-3 py-1.5 border border-ink/40 disabled:opacity-30 hover:border-ink"
      >Next →</button>
    </div>
  )
}

// ---------- App -------------------------------------------------------------

export default function App() {
  const [filters, setFilters] = useState({
    q: '', sentiment: '', source: '', category: '', sort: 'date', limit: 12, offset: 0,
  })
  const [data, setData] = useState({ total: 0, items: [] })
  const [stats, setStats] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  // Debounce search input
  const [debouncedQ, setDebouncedQ] = useState(filters.q)
  useEffect(() => {
    const id = setTimeout(() => setDebouncedQ(filters.q), 300)
    return () => clearTimeout(id)
  }, [filters.q])

  const queryString = useMemo(() => {
    const p = new URLSearchParams()
    if (debouncedQ) p.set('q', debouncedQ)
    if (filters.sentiment) p.set('sentiment', filters.sentiment)
    if (filters.source) p.set('source', filters.source)
    if (filters.category) p.set('category', filters.category)
    p.set('sort', filters.sort)
    p.set('limit', filters.limit)
    p.set('offset', filters.offset)
    return p.toString()
  }, [debouncedQ, filters.sentiment, filters.source, filters.category, filters.sort, filters.limit, filters.offset])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    fetch(`${API_BASE}/api/articles?${queryString}`)
      .then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json() })
      .then(j => { if (!cancelled) { setData(j); setError(null) } })
      .catch(e => { if (!cancelled) setError(e.message) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [queryString])

  useEffect(() => {
    fetch(`${API_BASE}/api/stats`).then(r => r.json()).then(setStats).catch(() => {})
  }, [data.total])

  const featured = data.items[0]
  const rest = data.items.slice(1)

  return (
    <div className="min-h-full">
      <Masthead stats={stats} />
      <Filters filters={filters} setFilters={setFilters} stats={stats} />

      <main className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-8 grid lg:grid-cols-12 gap-8">
        <div className="lg:col-span-8">
          {error && (
            <div className="border-2 border-negative bg-negative/5 p-4 mb-6 text-sm">
              <strong>Cannot reach the API:</strong> {error}<br />
              <span className="text-muted">Make sure the backend is running on port 8000.</span>
            </div>
          )}

          {loading && data.items.length === 0 && (
            <div className="space-y-6 animate-pulse">
              {[...Array(3)].map((_, i) => (
                <div key={i} className="border-b border-ink/20 pb-6">
                  <div className="h-4 w-24 bg-ink/10 mb-3" />
                  <div className="h-8 w-3/4 bg-ink/10 mb-3" />
                  <div className="h-4 w-full bg-ink/10 mb-1" />
                  <div className="h-4 w-5/6 bg-ink/10" />
                </div>
              ))}
            </div>
          )}

          {!loading && data.items.length === 0 && !error && (
            <div className="text-center py-20">
              <p className="font-display text-2xl mb-2">No headlines match.</p>
              <p className="text-sm text-muted">
                Try clearing your filters, or run the pipeline to fetch more articles:
                <br />
                <code className="font-mono text-xs">python -m pipeline.run_pipeline --query "tech"</code>
              </p>
            </div>
          )}

          {featured && <ArticleCard article={featured} featured />}
          {rest.map(a => <ArticleCard key={a.id} article={a} />)}

          <Pagination
            total={data.total}
            limit={filters.limit}
            offset={filters.offset}
            onChange={off => setFilters(f => ({ ...f, offset: off }))}
          />
        </div>

        <div className="lg:col-span-4">
          <Sidebar stats={stats} />
        </div>
      </main>

      <footer className="border-t-[3px] border-ink mt-12">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-6 text-[11px] small-caps flex flex-col sm:flex-row justify-between gap-2 text-muted">
          <span>The Signal · Built end-to-end · NewsData.io + Llama 3.1 + FastAPI + React</span>
          <span>Last refresh: {new Date().toLocaleTimeString()}</span>
        </div>
      </footer>
    </div>
  )
}