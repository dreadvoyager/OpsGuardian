import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const api = '/api/v1';
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'medium' });
const formatTime = (value) => dateFormat.format(new Date(value));

async function get(path, signal) {
  const response = await fetch(path, { cache: 'no-store', signal });
  if (!response.ok) throw new Error(`Request failed (HTTP ${response.status})`);
  return response.json();
}

function App() {
  const [page, setPage] = useState(null);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [timeline, setTimeline] = useState(null);
  const [timelineCursor, setTimelineCursor] = useState(0);
  const [revision, refresh] = useState(0);
  const [online, setOnline] = useState(false);
  const [error, setError] = useState(null);
  const [detailError, setDetailError] = useState(null);
  const [cursor, setCursor] = useState(null);

  useEffect(() => {
    let pending;
    const update = () => {
      if (pending) return;
      pending = window.setTimeout(() => {
        pending = null;
        refresh((value) => value + 1);
      }, 125);
    };
    const stream = new EventSource(`${api}/events`);
    stream.onopen = () => { setOnline(true); update(); };
    stream.onerror = () => { setOnline(false); update(); };
    stream.addEventListener('unavailable', () => setOnline(false));
    stream.addEventListener('incident', update);
    return () => { stream.close(); window.clearTimeout(pending); };
  }, []);

  useEffect(() => {
    if (online) return;
    const timer = window.setInterval(() => refresh((value) => value + 1), 5000);
    return () => window.clearInterval(timer);
  }, [online]);

  useEffect(() => {
    const request = new AbortController();
    const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : '';
    get(`${api}/incidents${query}`, request.signal).then((data) => {
      setPage(data);
      setError(null);
    }).catch((reason) => {
      if (!request.signal.aborted) setError(reason.message);
    });
    return () => request.abort();
  }, [revision, cursor]);

  useEffect(() => {
    if (!selected) return;
    const request = new AbortController();
    const incidentPath = `${api}/incidents/${encodeURIComponent(selected)}`;
    Promise.all([
      get(incidentPath, request.signal),
      get(`${incidentPath}/timeline?cursor=${timelineCursor}`, request.signal),
    ]).then(([incident, events]) => {
      setDetail(incident);
      setTimeline(events);
      setDetailError(null);
    }).catch((reason) => {
      if (!request.signal.aborted) setDetailError(reason.message);
    });
    return () => request.abort();
  }, [selected, revision, timelineCursor]);

  const choose = (id) => {
    if (id === selected) return;
    setSelected(id);
    setDetail(null);
    setTimeline(null);
    setTimelineCursor(0);
    setDetailError(null);
  };

  return (
    <>
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3">
            <span className="grid h-8 w-8 place-content-center rounded-lg bg-indigo-700 font-bold text-white" aria-hidden="true">O</span>
            <span className="font-semibold tracking-tight">OpsGuardian</span>
          </div>
          <p className="text-sm font-medium text-slate-600" role="status">
            Sandbox <span aria-hidden="true">·</span> {online ? 'Live updates' : 'Polling every 5s'}
          </p>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-5 py-9 sm:px-8">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Incidents</h1>
            <p className="mt-2 text-slate-600">Checkout alerts and their recorded timelines</p>
          </div>
          <button className="action" onClick={() => refresh((value) => value + 1)}>Refresh</button>
        </div>
        {error && <p role="alert" className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-rose-950">{error}. Showing any previously loaded incidents.</p>}
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          <section aria-label="Incident list" className="panel">
            <h2 className="border-b border-slate-200 px-5 py-4 text-lg font-semibold">Recent incidents</h2>
            {!page && !error && <p role="status" className="p-5 text-slate-600">Loading incidents…</p>}
            {page?.items.length === 0 && <p className="p-5 text-slate-600">No incidents recorded on this page.</p>}
            <ul className="divide-y divide-slate-200">
              {page?.items.map((incident) => (
                <li key={incident.id}>
                  <button className="incident-row w-full px-5 py-4 text-left" aria-pressed={selected === incident.id} onClick={() => choose(incident.id)}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold">{incident.rule_id === 'high_5xx' ? 'High checkout error rate' : incident.rule_id}</span>
                      <span className="rounded-md bg-amber-100 px-2 py-1 text-sm font-semibold text-amber-950">{incident.severity}</span>
                    </div>
                    <p className="mt-1 text-sm text-slate-600">{incident.service} · {incident.state}</p>
                    <p className="mt-2 text-sm text-slate-600">{formatTime(incident.opened_at)}</p>
                  </button>
                </li>
              ))}
            </ul>
            {(cursor || page?.next_cursor) && <div className="flex flex-wrap gap-3 border-t border-slate-200 p-4">
              {cursor && <button className="action" onClick={() => setCursor(null)}>Newest</button>}
              {page?.next_cursor && <button className="action" onClick={() => setCursor(page.next_cursor)}>Older incidents</button>}
            </div>}
          </section>
          <section aria-label="Incident details" className="panel">
            <h2 className="border-b border-slate-200 px-5 py-4 text-lg font-semibold">Incident details</h2>
            {detailError && <p role="alert" className="m-5 text-rose-900">{detailError}</p>}
            {!selected && <p className="p-5 text-slate-600">Select an incident to inspect its timeline.</p>}
            {selected && !detail && !detailError && <p role="status" className="p-5 text-slate-600">Loading timeline…</p>}
            {detail && <div className="p-5">
              <dl className="grid grid-cols-2 gap-4">
                <div><dt>State</dt><dd>{detail.state}</dd></div>
                <div><dt>Occurrences</dt><dd>{detail.occurrences}</dd></div>
                <div><dt>Service</dt><dd>{detail.service}</dd></div>
                <div><dt>Last seen</dt><dd>{formatTime(detail.last_seen_at)}</dd></div>
              </dl>
              <h3 className="mb-3 mt-6 font-semibold">Timeline</h3>
              <ol className="divide-y divide-slate-200">
                {timeline?.items.map((event) => <li className="py-3" key={event.id}>
                  <p className="font-medium">{event.summary}</p>
                  <p className="mt-1 text-sm text-slate-600">{formatTime(event.occurred_at)}</p>
                </li>)}
              </ol>
              {(timelineCursor > 0 || timeline?.next_cursor) && <div className="mt-3 flex flex-wrap gap-3">
                {timelineCursor > 0 && <button className="action" onClick={() => setTimelineCursor(0)}>First events</button>}
                {timeline?.next_cursor && <button className="action" onClick={() => setTimelineCursor(timeline.next_cursor)}>Later events</button>}
              </div>}
            </div>}
          </section>
        </div>
      </main>
    </>
  );
}

createRoot(document.getElementById('root')).render(<App />);
