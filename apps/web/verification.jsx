import React, { useEffect, useState } from 'react';
import { ChevronDown, FlaskConical } from 'lucide-react';

const checkLabels = {
  lint: 'Code style and syntax',
  security: 'Baseline security checks',
  backend: 'Python tests and coverage',
  frontend: 'Production frontend build',
};

const resultLabels = {
  pending: 'Queued', running: 'Running', passed: 'Passed', failed: 'Failed',
  skipped: 'Skipped', interrupted: 'Interrupted',
};

function Result({ status }) {
  return <span className="check-result" data-result={status}>{resultLabels[status] ?? status}</span>;
}

export function VerificationPanel({ formatTime }) {
  const [opened, setOpened] = useState(() => window.location.hash === '#project-checks');
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    const show = () => { if (window.location.hash === '#project-checks') setOpened(true); };
    window.addEventListener('hashchange', show);
    return () => window.removeEventListener('hashchange', show);
  }, []);

  useEffect(() => {
    if (!opened) return;
    const controller = new AbortController();
    let next;
    const update = async () => {
      try {
        const response = await fetch('/api/v1/verification', { cache: 'no-store', signal: controller.signal });
        if (!response.ok) throw new Error('Verification unavailable');
        const snapshot = await response.json();
        if (!controller.signal.aborted) {
          setReport(snapshot);
          setError(false);
        }
      } catch {
        if (!controller.signal.aborted) setError(true);
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
          next = window.setTimeout(update, 2000);
        }
      }
    };
    update();
    return () => { controller.abort(); window.clearTimeout(next); };
  }, [opened]);

  const groups = new Map();
  for (const test of report?.tests ?? []) {
    if (!groups.has(test.group)) groups.set(test.group, []);
    groups.get(test.group).push(test);
  }
  const paused = report?.status === 'running' && Date.now() - Date.parse(report.updated_at) > 90_000;

  return <details id="project-checks" className="panel project-checks group" open={opened}
    onToggle={(event) => setOpened(event.currentTarget.open)}>
    <summary className="timeline-summary items-center px-5">
      <FlaskConical size={18} className="text-indigo-600" aria-hidden="true" />
      <span className="flex-1 text-lg font-semibold">Project checks</span>
      {report && <Result status={report.status} />}
      <ChevronDown size={17} className="group-open:rotate-180" aria-hidden="true" />
    </summary>
    <div className="space-y-4 border-t border-slate-200 p-5">
      <p className="text-sm text-slate-600">Run <code>make test-live</code> in the project terminal to watch a local run here.</p>
      {loading && <p role="status" className="text-sm text-slate-600">Loading project checks…</p>}
      {error && <p role="alert" className="text-sm text-rose-900">
        The latest local result is unavailable.{report && ' Showing the last result received.'}
      </p>}
      {!loading && !error && !report && <p className="text-sm text-slate-600">No local run recorded yet.</p>}
      {report && <>
        <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-700" role="status">
          <span>Local run · {report.passed} passed · {report.failed} failed · {report.skipped} skipped · {report.collected} collected</span>
          <span>{paused ? 'Updates paused · ' : 'Last update '}<time dateTime={report.updated_at}>{formatTime(report.updated_at)}</time></span>
        </p>
        <ul className="check-suites" aria-label="Verification checks">
          {report.checks.map((check) => <li key={check.name}>
            <span>{checkLabels[check.name]}</span><Result status={check.status} />
          </li>)}
        </ul>
        {groups.size > 0 && <details className="rounded-lg border border-slate-200 px-3 text-sm">
          <summary className="cursor-pointer py-3 font-semibold">Individual backend tests</summary>
          <div className="check-test-groups">
            {[...groups].map(([name, tests]) => <details key={name}>
              <summary className="cursor-pointer font-medium capitalize">{name.replaceAll('_', ' ')} ({tests.length})</summary>
              <ul>{tests.map((test) => <li key={test.id}>
                <span className="break-words">{test.name.replace(/^test_/, '').replaceAll('_', ' ')}</span>
                <Result status={test.status} />
              </li>)}</ul>
            </details>)}
          </div>
          {report.tests.length < report.collected && <p className="py-3 text-slate-600">Showing {report.tests.length} individual results.</p>}
        </details>}
      </>}
    </div>
  </details>;
}
