import { useState } from 'react'
import { api } from '../api.js'
import Icon from './Icon.jsx'
import { DataTable, Drawer, Pill, Skeleton } from './ui.jsx'

/* Optional add-on: "Check bank links". Remove = delete this file, its one use in pages/Overview.jsx and src/api/links_api.py
   (or set LINK_CHECK=false in .env to hide it). */

const KIND = { ok: ['ok', 'check'], blocked: ['warn', 'shield'], broken: ['bad', 'x'], down: ['bad', 'alert'] }
const host = (u) => { try { return new URL(u).host.replace(/^www\./, '') } catch { return u } }

function Summary({ r }) {
  const c = r.counts
  return (
    <div className="link-sum">
      <div className={`link-big ${c.ok === r.total ? 'all' : ''}`}><b>{c.ok}</b> of {r.total} links working</div>
      <div className="link-pills">
        <Pill kind="ok" icon="check">{c.ok} working</Pill>
        {c.blocked > 0 && <Pill kind="warn" icon="shield">{c.blocked} refuse automated checks</Pill>}
        {c.broken > 0 && <Pill kind="bad" icon="x">{c.broken} broken</Pill>}
        {c.down > 0 && <Pill kind="bad" icon="alert">{c.down} not reachable</Pill>}
      </div>
      <div className="hint">Checked {new Date(r.checked_at).toLocaleString()} · one polite request per page, security checks on</div>
    </div>
  )
}

export function LinkCheckButton() {
  const [open, setOpen] = useState(false)
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const run = () => { setBusy(true); setErr(null); api.linkCheck().then(setRes, setErr).finally(() => setBusy(false)) }
  const start = () => { setOpen(true); if (!res && !busy) run() }
  const cols = [
    { key: 'status', label: 'Status', render: (v, r) => <Pill kind={KIND[v][0]} icon={KIND[v][1]}>{r.verdict}</Pill> },
    { key: 'bank', label: 'Bank', render: (v) => <b>{v}</b> },
    { key: 'url', label: 'Page', render: (v, r) => <a href={v} target="_blank" rel="noopener noreferrer" title={v} className="link-url">{host(v)}<Icon name="arrow" size={12} /></a> },
    { key: 'detail', label: 'Result', render: (v, r) => <span title={r.redirected_to ? `Redirected to ${r.redirected_to}` : ''}>{v}{r.redirected_to ? ' · redirected' : ''}</span> },
    { key: 'ms', label: 'Time', num: true, render: (v) => (v >= 1000 ? `${(v / 1000).toFixed(1)} s` : `${v} ms`) },
  ]
  return (
    <>
      <button className="btn sm" onClick={start} title="Check that every bank page used for rates opens"><Icon name="shield" size={15} />Check bank links</button>
      {open && (
        <Drawer title="Bank link check" subtitle="Does every official bank page used for rates open right now?" onClose={() => setOpen(false)}>
          {busy && !res && <><div className="hint" style={{ marginBottom: 10 }}>Checking every bank page - this takes up to a minute…</div><Skeleton h={300} /></>}
          {err && <div className="pill bad" style={{ marginBottom: 12 }}>{err.message}</div>}
          {res && (
            <div style={{ opacity: busy ? 0.55 : 1 }}>
              <Summary r={res} />
              <DataTable cols={cols} rows={res.rows} />
              <p className="hint" style={{ marginTop: 12 }}>
                <b>Not reachable</b> can also mean this computer's network cannot see that site (for example outside the office network). <b>Refuses automated checks</b> means
                the site answered but blocks scripts - open the link to confirm it works in a browser.
              </p>
            </div>)}
          <div className="row" style={{ marginTop: 14, justifyContent: 'flex-end' }}>
            <button className="btn primary" onClick={run} disabled={busy}><Icon name="refresh" size={15} />{busy ? 'Checking…' : 'Check again'}</button>
          </div>
        </Drawer>)}
    </>
  )
}
