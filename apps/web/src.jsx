import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity, AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, CircleDot, Clock3, ExternalLink,
  FlaskConical, LayoutGrid, ListFilter, LoaderCircle, Menu, Radio, RefreshCw, Search, Shield, WifiOff, X,
} from 'lucide-react';
import './style.css';
import { VerificationPanel } from './verification.jsx';

const api = '/api/v1';
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'medium' });
const formatTime = (value) => dateFormat.format(new Date(value));
const incidentTypes = [
  { id: '', label: 'All incidents', filter: 'All types', icon: LayoutGrid },
  { id: 'high_5xx', label: 'High checkout error rate', filter: 'Errors', icon: AlertTriangle },
  { id: 'high_latency', label: 'High checkout latency', filter: 'Latency', icon: Clock3 },
  { id: 'telemetry_unavailable', label: 'Checkout telemetry unavailable', filter: 'Telemetry', icon: WifiOff },
];
const incidentTitle = (incident) => (
  incidentTypes.find(({ id }) => id === incident.rule_id)?.label ?? incident.rule_id
);

function WorkspaceNavigation() {
  const [open, setOpen] = useState(false);
  return (
    <aside className="workspace-rail">
      <div className="workspace-brand">
        <a className="brand-link" href="/dashboard/">
          <span className="brand-mark"><Shield size={20} aria-hidden="true" /></span>
          <span>OpsGuardian</span>
        </a>
        <button
          className="mobile-menu"
          aria-label={open ? 'Close navigation' : 'Open navigation'}
          aria-expanded={open}
          aria-controls="workspace-nav"
          onClick={() => setOpen((value) => !value)}
        >
          {open ? <X size={21} aria-hidden="true" /> : <Menu size={21} aria-hidden="true" />}
        </button>
      </div>
      <nav id="workspace-nav" aria-label="Dashboard tools" className="workspace-nav" data-open={open}>
        <a className="nav-link" href="/dashboard/" aria-current="page">
          <LayoutGrid size={18} aria-hidden="true" /> Incidents
        </a>
        <a className="nav-link" href="#project-checks" onClick={() => setOpen(false)}>
          <FlaskConical size={18} aria-hidden="true" /> Project checks
        </a>
        <div className="nav-group">
          <p className="nav-label">Monitoring</p>
          <a className="nav-link" href="http://127.0.0.1:9090/alerts">
            <Radio size={17} aria-hidden="true" /> Prometheus alerts
            <ExternalLink className="nav-external" size={13} aria-hidden="true" />
          </a>
          <a className="nav-link" href="http://127.0.0.1:9090/targets">
            <Activity size={17} aria-hidden="true" /> Scrape targets
            <ExternalLink className="nav-external" size={13} aria-hidden="true" />
          </a>
        </div>
      </nav>
    </aside>
  );
}

function LiveHeader({ online, lastUpdated, loading, refresh }) {
  return (
    <header className="live-header">
      <div className="signal-rings" data-live={online} aria-hidden="true">
        <span /><span /><span />
      </div>
      <div className="live-header-content">
        <p className="stream-status" role="status" data-live={online}>
          <span className="stream-dot" aria-hidden="true" />
          Sandbox <span aria-hidden="true">·</span> {online ? 'Live updates' : 'Polling every 5s'}
        </p>
        <h1>Incidents</h1>
        <p className="live-description">Detect checkout incidents, review the evidence, approve remediation and verify recovery.</p>
        <div className="live-actions">
          <button className="action hero-action" disabled={loading} onClick={refresh}>
            {loading ? <Spinner /> : <RefreshCw size={16} aria-hidden="true" />}
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
          {lastUpdated && <span>
            Last updated <time dateTime={lastUpdated.toISOString()}>{lastUpdated.toLocaleTimeString()}</time>
          </span>}
        </div>
      </div>
    </header>
  );
}

function IncidentRow({ incident, active, updated, select }) {
  const Icon = incidentTypes.find(({ id }) => id === incident.rule_id)?.icon ?? AlertTriangle;
  return (
    <li className="incident-list-item">
      <button
        className="incident-row"
        aria-pressed={active}
        data-updated={updated}
        onClick={select}
      >
        <span className="incident-icon" data-type={incident.rule_id}><Icon size={18} aria-hidden="true" /></span>
        <span className="incident-caption">
          <span className="block break-words font-semibold">{incidentTitle(incident)}</span>
          <span className="break-words font-mono text-sm font-semibold text-teal-800">{incident.reference}</span>
          <span className="incident-meta">{incident.service} <span aria-hidden="true">·</span> {incident.state}</span>
          {incident.recovery_status && incident.state !== 'ARCHIVED' &&
            <span className="incident-stage">{recoveryStatus[incident.recovery_status]}</span>}
          <time className="incident-meta" dateTime={incident.closed_at || incident.status_updated_at || incident.opened_at}>
            {incident.closed_at ? 'Closed ' : 'Updated '}
            {formatTime(incident.closed_at || incident.status_updated_at || incident.opened_at)}
          </time>
          {incident.is_fixture && <span className="incident-meta font-medium">Demo example</span>}
        </span>
        <span className="incident-trailing">
          <span className="severity" data-severity={incident.severity}>{incident.severity}</span>
          <ChevronRight size={16} className="incident-chevron" aria-hidden="true" />
        </span>
      </button>
    </li>
  );
}

function Spinner() {
  return <LoaderCircle size={17} className="motion-safe:animate-spin" aria-hidden="true" />;
}

function LoadingPanel({ label }) {
  return (
    <div className="space-y-4 p-5">
      <p role="status" className="flex items-center gap-2 text-sm font-medium text-indigo-700">
        <Spinner /> {label}
      </p>
      <div aria-hidden="true" className="space-y-3 motion-safe:animate-pulse">
        <div className="h-3 w-2/3 rounded bg-slate-200" />
        <div className="h-3 w-2/5 rounded bg-slate-200" />
      </div>
    </div>
  );
}

function TimelineEntry({ event }) {
  return (
    <li>
      <details className="group">
        <summary className="timeline-summary">
          <CircleDot size={16} className="mt-0.5 shrink-0 text-indigo-600" aria-hidden="true" />
          <span className="min-w-0 flex-1">
            <span className="block font-medium">{event.summary}</span>
            <span className="mt-1 flex flex-wrap gap-x-3 text-sm text-slate-600">
              <time dateTime={event.occurred_at}>{formatTime(event.occurred_at)}</time>
              {event.actor_id && <span>{event.actor_id}</span>}
            </span>
          </span>
          <ChevronDown size={17} className="shrink-0 text-slate-500 group-open:rotate-180" aria-hidden="true" />
        </summary>
        <dl className="mb-3 ml-6 grid gap-3 rounded-lg bg-slate-50 p-3 sm:grid-cols-2">
          <div><dt>Event type</dt><dd>{event.event_type}</dd></div>
          <div><dt>Sequence</dt><dd>{event.seq}</dd></div>
          <div><dt>Actor</dt><dd>{event.actor_id ? `${event.actor_id} (${event.actor_type})` : 'Unrecorded'}</dd></div>
          <div><dt>Decision</dt><dd>{event.decision || 'Unrecorded'}</dd></div>
          {event.correlation_id && <div className="sm:col-span-2">
            <dt>Correlation ID</dt><dd className="break-all font-mono text-xs">{event.correlation_id}</dd>
          </div>}
        </dl>
      </details>
    </li>
  );
}

const evidenceGaps = {
  alert_receipt: 'Verified alert receipt',
  prometheus_sample: 'Prometheus sample at incident creation',
  correlated_logs: 'Correlated application logs',
  verified_deployment: 'Verified deployment revision',
};

function metricValue({ value, unit }) {
  if (value === null) return null;
  if (unit === 'ratio') return new Intl.NumberFormat(undefined, {
    style: 'percent', maximumFractionDigits: 1,
  }).format(value);
  if (unit === 'seconds') return `${(value * 1000).toFixed(0)} ms`;
  return value === 1 ? 'Responded' : 'Unreachable';
}

function InvestigationPanel({ incidentId }) {
  const [opened, setOpened] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (!opened || result) return;
    const request = new AbortController();
    get(`${api}/incidents/${encodeURIComponent(incidentId)}/investigation`, request.signal)
      .then((data) => { if (!request.signal.aborted) setResult(data); })
      .catch((reason) => { if (!request.signal.aborted) setError(reason.message); });
    return () => request.abort();
  }, [opened, result, incidentId, attempt]);

  return (
    <details className="group mt-5 rounded-xl border border-slate-200 px-4" onToggle={(event) => setOpened(event.currentTarget.open)}>
      <summary className="timeline-summary items-center">
        <Search size={17} className="text-teal-700" aria-hidden="true" />
        <span className="flex-1 font-semibold">Investigation</span>
        <ChevronDown size={17} className="shrink-0 text-slate-500 group-open:rotate-180" aria-hidden="true" />
      </summary>
      {opened && !result && !error && <LoadingPanel label="Gathering evidence…" />}
      {error && <div className="pb-4">
        <p role="alert" className="mb-2 text-rose-900">{error}</p>
        <button className="action" onClick={() => { setError(null); retry((value) => value + 1); }}>
          Try again
        </button>
      </div>}
      {result && <div className="space-y-4 pb-4">
        <p className="text-sm text-slate-600">
          {result.storage === 'saved' ? (
            <>Saved evidence · <time dateTime={result.captured_at}>{formatTime(result.captured_at)}</time></>
          ) : 'Evidence gathered on demand'}
        </p>
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
          <p className="text-sm font-semibold text-amber-950">Needs investigation · Rule-based</p>
          <p className="mt-1 font-medium">{result.diagnosis.symptom}</p>
          <p className="mt-1 text-sm text-slate-700">{result.diagnosis.reason}</p>
        </div>
        {result.bundle.observations.length > 0 && <div>
          <h3 className="mb-2 font-semibold">Evidence</h3>
          <ul className="divide-y divide-slate-200">
            {result.bundle.observations.map((item) => <li key={item.id} className="py-2">
              <div className="flex flex-wrap justify-between gap-1">
                <span className="text-sm font-semibold capitalize">{item.source}</span>
                <time dateTime={item.observed_at} className="text-sm text-slate-600">{formatTime(item.observed_at)}</time>
              </div>
              <p className="mt-1 text-sm text-slate-700">{item.summary} {metricValue(item)}</p>
            </li>)}
          </ul>
        </div>}
        <div>
          <h3 className="font-semibold">Missing evidence</h3>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">
            {result.bundle.missing.map((gap) => <li key={gap}>{evidenceGaps[gap]}</li>)}
          </ul>
        </div>
      </div>}
    </details>
  );
}

const recoveryStatus = {
  proposed: 'Awaiting approval',
  approved: 'Approved for local rollout',
  deploying: 'Applying approved image',
  verifying: 'Checking the recovery window',
  verified: 'Recovery verified',
  failed: 'Recovery requires review',
};

function IncidentProgress({ incident, view, unavailable }) {
  if (incident.state === 'ARCHIVED') return <section aria-label="Incident progress" className="incident-progress">
    <h3 className="font-semibold">Incident progress</h3>
    <p className="mt-2 text-sm text-slate-600">
      {incident.is_fixture ? 'Archived demo example' : 'Archived incident'}
      {incident.closed_at && <> · <time dateTime={incident.closed_at}>{formatTime(incident.closed_at)}</time></>}
    </p>
  </section>;

  const status = incident.recovery_status;
  const recovery = view?.recovery;
  const verified = status === 'verified' && incident.state === 'RESOLVED';
  const decision = status && status !== 'proposed';
  const applying = status === 'deploying';
  const applied = verified || status === 'verifying' || status === 'failed';
  const failed = status === 'failed' || incident.state === 'ROLLBACK_REQUIRED';
  const waiting = view?.enabled ? 'Waiting for rollout' : 'Manual review required';
  const steps = [
    { label: 'Detection', text: 'Alert received', kind: 'done', at: incident.opened_at },
    { label: 'Investigation', text: incident.evidence_captured_at ? 'Evidence saved' : 'Evidence pending',
      kind: incident.evidence_captured_at ? 'done' : 'pending', at: incident.evidence_captured_at },
    { label: 'Approval', text: decision ? 'Granted' : status === 'proposed' ? 'Awaiting approval'
        : view?.enabled ? 'Awaiting proposal' : 'Manual review required',
      kind: decision ? 'done' : status === 'proposed' ? 'active' : 'pending', at: view?.approved_at },
    { label: 'Remediation', text: applied ? 'Image rollout observed' : applying ? 'Applying approved image' : waiting,
      kind: applied ? 'done' : applying ? 'active' : 'pending', at: recovery?.observed_at || recovery?.started_at },
    { label: 'Resolution', text: verified ? 'Recovery verified' : failed ? 'Recovery requires review'
        : status === 'verifying' ? 'Checking service health' : waiting,
      kind: verified ? 'done' : failed ? 'blocked' : status === 'verifying' ? 'active' : 'pending',
      at: recovery?.completed_at },
  ];
  return <section aria-label="Incident progress" className="incident-progress">
    <h3 className="font-semibold">Incident progress</h3>
    {unavailable && <p className="mt-2 text-sm text-slate-600">Recovery timestamps are unavailable.</p>}
    <ol className="progress-steps">
      {steps.map(({ label, text, kind, at }) => <li key={label} data-kind={kind}
        aria-current={kind === 'active' ? 'step' : undefined}>
        <span className="progress-marker" aria-hidden="true">
          {kind === 'done' ? <CheckCircle2 size={16} /> : kind === 'blocked' ? <AlertTriangle size={16} /> : <CircleDot size={16} />}
        </span>
        <div className="min-w-0">
          <p className="font-semibold">{label}</p>
          <p className="progress-description">{text}</p>
          {at && <time className="progress-time" dateTime={at}>{formatTime(at)}</time>}
        </div>
      </li>)}
    </ol>
  </section>;
}

function RecoveryPanel({ incident, view, onChange }) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const path = `${api}/incidents/${encodeURIComponent(incident.id)}/recovery`;

  if (!view?.enabled || incident.state === 'ARCHIVED') return null;
  const recovery = view.recovery;
  const approve = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const token = new FormData(form).get('approval-token');
    form.reset();
    setBusy(true);
    setError(null);
    try {
      const response = await fetch(`${path}/approve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ state_version: incident.state_version, image_id: recovery.image_id }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Approval failed');
    } catch (reason) {
      setError(reason.message);
    } finally {
      onChange();
      setBusy(false);
    }
  };

  return <section aria-label="Sandbox recovery" className="mt-5 space-y-3 rounded-xl border border-slate-200 p-4">
    <h3 className="flex items-center gap-2 font-semibold"><Shield size={17} aria-hidden="true" /> Sandbox recovery</h3>
    <p className="text-sm font-semibold text-teal-900" role="status">
      {recovery ? recoveryStatus[recovery.status] : 'Waiting for a recovery proposal'}
    </p>
    {recovery && <dl className="space-y-2 text-sm">
      <div><dt className="font-medium">Known-good image ID</dt><dd className="break-all font-mono">{recovery.image_id}</dd></div>
      {recovery.expires_at && recovery.status === 'approved' && <div><dt className="font-medium">Approval expires</dt>
        <dd><time dateTime={recovery.expires_at}>{formatTime(recovery.expires_at)}</time></dd></div>}
      {recovery.completed_at && <div><dt className="font-medium">Verification finished</dt>
        <dd><time dateTime={recovery.completed_at}>{formatTime(recovery.completed_at)}</time></dd></div>}
    </dl>}
    {recovery?.status === 'proposed' && <form onSubmit={approve} className="space-y-3">
      <label className="block text-sm font-medium">Sandbox approver token
        <input className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2" name="approval-token"
          type="password" autoComplete="off" spellCheck="false" minLength={32} maxLength={128} required />
      </label>
      <button className="action" disabled={busy} type="submit">
        {busy && <Spinner />}{busy ? 'Approving…' : 'Approve this image'}
      </button>
    </form>}
    {error && <p role="alert" className="text-sm text-rose-900">{error}</p>}
  </section>;
}

async function get(path, signal) {
  const response = await fetch(path, { cache: 'no-store', signal });
  if (!response.ok) throw new Error(`Request failed (HTTP ${response.status})`);
  return response.json();
}

function exactReference(value) {
  const candidate = value.trim().toUpperCase();
  if (!/^INC[0-9]{3,19}$/.test(candidate)) return null;
  const number = BigInt(candidate.slice(3));
  return number > 0n && number <= 9223372036854775807n
    && `INC${String(number).padStart(3, '0')}` === candidate ? candidate : null;
}

function App() {
  const [page, setPage] = useState(null);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [timeline, setTimeline] = useState(null);
  const [recoveryView, setRecoveryView] = useState(null);
  const [recoveryUnavailable, setRecoveryUnavailable] = useState(false);
  const [timelineCursor, setTimelineCursor] = useState(0);
  const [revision, refresh] = useState(0);
  const [online, setOnline] = useState(false);
  const [error, setError] = useState(null);
  const [detailError, setDetailError] = useState(null);
  const [cursor, setCursor] = useState(null);
  const [rule, setRule] = useState('');
  const [lifecycle, setLifecycle] = useState('open');
  const [query, setQuery] = useState('');
  const [listLoading, setListLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [updatedIncident, setUpdatedIncident] = useState(null);
  const detailsPanel = useRef(null);
  const search = query.trim().toLowerCase();
  const exact = exactReference(query);
  const visibleIncidents = page?.items.filter((incident) => (
    [incidentTitle(incident), incident.reference, incident.service, incident.state, incident.severity,
      recoveryStatus[incident.recovery_status] ?? '']
      .some((value) => value.toLowerCase().includes(search))
  )) ?? [];

  useEffect(() => {
    let pending;
    let highlightTimer;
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
    stream.addEventListener('incident', (event) => {
      // Keep the server authoritative. Stream messages only trigger a refresh and highlight.
      try {
        const { incident_id: id } = JSON.parse(event.data);
        if (typeof id === 'string') {
          setUpdatedIncident(id);
          window.clearTimeout(highlightTimer);
          highlightTimer = window.setTimeout(() => setUpdatedIncident(null), 1800);
        }
      } catch {
        // A malformed notification still triggers a refresh from the incident API.
      }
      update();
    });
    return () => {
      stream.close();
      window.clearTimeout(pending);
      window.clearTimeout(highlightTimer);
    };
  }, []);

  const evidencePending = Boolean(detail && !detail.closed_at && !detail.evidence_captured_at);
  useEffect(() => {
    if (online && !evidencePending) return;
    const timer = window.setInterval(() => refresh((value) => value + 1), 5000);
    return () => window.clearInterval(timer);
  }, [online, evidencePending]);

  useEffect(() => {
    const request = new AbortController();
    const params = new URLSearchParams();
    if (!exact) params.set('lifecycle', lifecycle);
    if (cursor) params.set('cursor', cursor);
    if (rule) params.set('rule_id', rule);
    if (exact) params.set('reference', exact);
    setListLoading(true);
    get(`${api}/incidents?${params}`, request.signal).then((data) => {
      if (request.signal.aborted) return;
      setPage(data);
      setError(null);
      setLastUpdated(new Date());
    }).catch((reason) => {
      if (!request.signal.aborted) setError(reason.message);
    }).finally(() => {
      if (!request.signal.aborted) setListLoading(false);
    });
    return () => request.abort();
  }, [revision, cursor, rule, exact, lifecycle]);

  useEffect(() => {
    if (!selected) return;
    const request = new AbortController();
    const incidentPath = `${api}/incidents/${encodeURIComponent(selected)}`;
    setDetailLoading(true);
    Promise.all([
      get(incidentPath, request.signal),
      get(`${incidentPath}/timeline?cursor=${timelineCursor}`, request.signal),
    ]).then(([incident, events]) => {
      if (request.signal.aborted) return;
      setDetail(incident);
      setTimeline(events);
      setDetailError(null);
    }).catch((reason) => {
      if (!request.signal.aborted) setDetailError(reason.message);
    }).finally(() => {
      if (!request.signal.aborted) setDetailLoading(false);
    });
    return () => request.abort();
  }, [selected, revision, timelineCursor]);

  const detailVersion = detail?.state_version;
  useEffect(() => {
    if (!selected || !detailVersion) return;
    const request = new AbortController();
    get(`${api}/incidents/${encodeURIComponent(selected)}/recovery`, request.signal).then((view) => {
      if (request.signal.aborted) return;
      setRecoveryView(view);
      setRecoveryUnavailable(false);
    }).catch(() => {
      if (request.signal.aborted) return;
      setRecoveryView(null);
      setRecoveryUnavailable(true);
    });
    return () => request.abort();
  }, [selected, detailVersion, revision]);

  const choose = (id) => {
    if (id === selected) return;
    setSelected(id);
    setDetail(null);
    setTimeline(null);
    setRecoveryView(null);
    setRecoveryUnavailable(false);
    setTimelineCursor(0);
    setDetailError(null);
    if (window.matchMedia('(max-width: 767px)').matches) {
      const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      detailsPanel.current?.scrollIntoView({ behavior: reducedMotion ? 'instant' : 'smooth' });
    }
  };

  const changeType = (type) => {
    if (type === rule) return;
    setRule(type);
    setCursor(null);
    setPage(null);
    setError(null);
    setListLoading(true);
  };

  const changeLifecycle = (value) => {
    if (lifecycle === value && !exact) return;
    setLifecycle(value);
    if (exact) setQuery('');
    setCursor(null);
    setPage(null);
    setError(null);
    setListLoading(true);
  };

  const changeSearch = (value) => {
    if (exact || exactReference(value)) setCursor(null);
    setQuery(value);
  };

  return (
    <div className="workspace">
      <WorkspaceNavigation />
      <main className="workspace-main">
        <LiveHeader online={online} lastUpdated={lastUpdated} loading={listLoading}
          refresh={() => refresh((value) => value + 1)} />
        {error && <p role="alert" className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-rose-950">{error}. Showing any previously loaded incidents.</p>}
        <div className="incident-grid">
          <section aria-label="Incident list" aria-busy={listLoading} className="panel">
            <div className="border-b border-slate-200 px-5 py-4">
              <h2 className="flex items-center gap-2 text-lg font-semibold">
                <ListFilter size={18} className="text-indigo-600" aria-hidden="true" /> Incident queue
              </h2>
              <div className="incident-queues" role="group" aria-label="Incident status">
                <button aria-pressed={!exact && lifecycle === 'open'} onClick={() => changeLifecycle('open')}>
                  <Activity size={17} aria-hidden="true" /> Open incidents
                </button>
                <button aria-pressed={!exact && lifecycle === 'closed'} onClick={() => changeLifecycle('closed')}>
                  <CheckCircle2 size={17} aria-hidden="true" /> Closed incidents
                </button>
              </div>
              <div className="type-filters" role="group" aria-label="Incident type">
                {incidentTypes.map(({ id, filter }) => (
                  <button key={id} aria-pressed={rule === id} onClick={() => changeType(id)}>{filter}</button>
                ))}
              </div>
              <div className="filter-field mt-3">
                <Search size={16} aria-hidden="true" />
                <input aria-label="Filter incidents or find an exact ID" placeholder="Filter or enter incident ID" type="search"
                  value={query} onChange={(event) => changeSearch(event.target.value)} />
                {query && <button aria-label="Clear filter" type="button" onClick={() => changeSearch('')}>
                  <X size={17} aria-hidden="true" />
                </button>}
              </div>
            </div>
            <h3 className="sr-only">{exact ? 'Search results across both queues' : lifecycle === 'open' ? 'Open incidents' : 'Closed incidents'}</h3>
            {!page && !error && <LoadingPanel label="Loading incidents…" />}
            {page?.items.length === 0 && <p className="p-5 text-slate-600">
              {exact ? 'No incident matches this ID in the current filter.' : 'No incidents recorded on this page.'}
            </p>}
            {page?.items.length > 0 && visibleIncidents.length === 0 &&
              <p className="p-5 text-slate-600" role="status">No incidents match this filter.</p>}
            <ul className="incident-list" key={`${rule}-${lifecycle}`}>
              {visibleIncidents.map((incident) => (
                <IncidentRow key={incident.id} incident={incident} active={selected === incident.id}
                  updated={updatedIncident === incident.id} select={() => choose(incident.id)} />
              ))}
            </ul>
            {(cursor || page?.next_cursor) && <div className="flex flex-wrap gap-3 border-t border-slate-200 p-4">
              {cursor && <button className="action" onClick={() => setCursor(null)}>Newest</button>}
              {page?.next_cursor && <button className="action" onClick={() => setCursor(page.next_cursor)}>Older incidents</button>}
            </div>}
          </section>
          <section ref={detailsPanel} aria-label="Incident details"
            aria-busy={selected !== null && detailLoading} className="panel details-panel">
            <h2 className="flex items-center justify-between gap-2 border-b border-slate-200 px-5 py-4 text-lg font-semibold">
              <span className="flex items-center gap-2"><Activity size={18} className="text-indigo-600" aria-hidden="true" /> Incident details</span>
              {detail && detailLoading && <span className="text-indigo-700" role="status" aria-label="Updating details"><Spinner /></span>}
            </h2>
            {detailError && <p role="alert" className="m-5 text-rose-900">{detailError}</p>}
            {!selected && <div className="details-empty">
              <span className="empty-icon"><Activity size={26} aria-hidden="true" /></span>
              <p className="font-semibold">Select an incident</p>
              <p className="text-sm text-slate-600">Its status and timeline will appear here.</p>
            </div>}
            {selected && !detail && !detailError && <LoadingPanel label="Loading timeline…" />}
            {detail && <div key={detail.id} className="detail-content p-5">
              <p className="mb-3 font-mono text-sm font-semibold text-teal-800" aria-label="Incident reference">
                {detail.reference}
              </p>
              <dl className="detail-facts">
                <div><dt>State</dt><dd>{detail.state}</dd></div>
                <div><dt>Occurrences</dt><dd>{detail.occurrences}</dd></div>
                <div><dt>Service</dt><dd>{detail.service}</dd></div>
                <div><dt>Last seen</dt><dd>{formatTime(detail.last_seen_at)}</dd></div>
                {detail.closed_at && <div><dt>{detail.state === 'ARCHIVED' ? 'Archived' : 'Resolved'}</dt>
                  <dd><time dateTime={detail.closed_at}>{formatTime(detail.closed_at)}</time></dd></div>}
                {detail.is_fixture && <div><dt>Source</dt><dd>Demo example</dd></div>}
              </dl>
              <IncidentProgress incident={detail} view={recoveryView} unavailable={recoveryUnavailable} />
              <div className="mb-3 mt-6 flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold">Audit timeline</h3>
                <a className="action" href={`${api}/incidents/${encodeURIComponent(detail.reference)}/export`} download>
                  Download audit JSON
                </a>
              </div>
              <ol className="detail-timeline">
                {timeline?.items.map((event) => <TimelineEntry key={event.id} event={event} />)}
              </ol>
              {(timelineCursor > 0 || timeline?.next_cursor) && <div className="mt-3 flex flex-wrap gap-3">
                {timelineCursor > 0 && <button className="action" onClick={() => setTimelineCursor(0)}>First events</button>}
                {timeline?.next_cursor && <button className="action" onClick={() => setTimelineCursor(timeline.next_cursor)}>Later events</button>}
              </div>}
              <InvestigationPanel incidentId={detail.id} />
              {detail.rule_id === 'high_5xx' && <RecoveryPanel incident={detail} view={recoveryView}
                onChange={() => refresh((value) => value + 1)} />}
            </div>}
          </section>
        </div>
        <VerificationPanel formatTime={formatTime} />
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<App />);
