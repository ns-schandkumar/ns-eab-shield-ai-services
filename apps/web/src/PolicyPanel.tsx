import { useEffect, useState } from 'react';

import { ApiError, shieldApi } from './api';
import type { Policy, PolicyEntry } from './api';

const OWNER = 'hackathon-admin@example.com';

export default function PolicyPanel() {
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [entries, setEntries] = useState<PolicyEntry[]>([]);
  const [keyword, setKeyword] = useState('sponsored content');
  const [origin, setOrigin] = useState('https://approved.example');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('Manage enterprise keywords and site exceptions.');
  const [error, setError] = useState('');

  useEffect(() => {
    void shieldApi.getDraftPolicy()
      .catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.code === 'POLICY_DRAFT_NOT_FOUND') {
          return shieldApi.getCurrentPolicy();
        }
        throw reason;
      })
      .then((loaded) => {
        setPolicy(loaded);
        setEntries(loaded.entries);
      })
      .catch((reason: unknown) => {
        if (!(reason instanceof ApiError && reason.code === 'POLICY_NOT_FOUND')) {
          setError(reason instanceof Error ? reason.message : String(reason));
        }
      });
  }, []);

  function addEntry(entry: PolicyEntry) {
    setEntries((current) => [...current, entry]);
    setMessage(`Added ${entry.entry_type} to the unpublished policy.`);
  }

  function addKeyword() {
    addEntry({
      entry_type: 'keyword',
      value: keyword,
      action: 'candidate',
      category: 'sponsored_content',
      mandatory: false,
      reason: 'Hackathon sponsored-content keyword',
      owner: OWNER,
      enabled: true,
      keyword_spec: { language: 'en', match: 'phrase', scopes: ['element_label'] },
    });
  }

  function addOrigin() {
    addEntry({
      entry_type: 'origin',
      value: origin,
      action: 'allow',
      category: 'ads',
      mandatory: false,
      reason: 'Approved hackathon business application',
      owner: OWNER,
      enabled: true,
    });
  }

  async function save() {
    setBusy(true);
    setError('');
    try {
      const draft = await shieldApi.savePolicy(entries);
      setPolicy(draft);
      setEntries(draft.entries);
      setMessage(`Saved policy draft revision ${draft.revision}.`);
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function publish() {
    setBusy(true);
    setError('');
    try {
      await shieldApi.savePolicy(entries);
      const published = await shieldApi.publishPolicy();
      setPolicy(published);
      setEntries(published.entries);
      setMessage(`Published signed policy revision ${published.revision}.`);
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" id="policies">
      <div className="panel-heading"><div><span className="step-label">POLICY</span><h2>Keywords, allowlists, and enterprise policy</h2></div>{policy && <span className="pill">Revision {policy.revision} · {policy.state}</span>}</div>
      {message && <div className="notice success">{message}</div>}
      {error && <div className="notice error">{error}</div>}
      <div className="policy-forms">
        <div><label>Keyword phrase<input value={keyword} onChange={(e) => setKeyword(e.target.value)} /></label><button type="button" onClick={addKeyword}>Add keyword</button></div>
        <div><label>Allowed origin<input value={origin} onChange={(e) => setOrigin(e.target.value)} /></label><button type="button" onClick={addOrigin}>Add allowed origin</button></div>
      </div>
      <div className="entry-list">
        {entries.map((entry, index) => <div className="entry" key={entry.id ?? `${entry.entry_type}-${index}`}><span className="entry-type">{entry.entry_type}</span><strong>{entry.normalized_value ?? entry.value}</strong><span>{entry.category} · {entry.action}</span><button className="remove" type="button" onClick={() => setEntries(entries.filter((_, itemIndex) => itemIndex !== index))}>Remove</button></div>)}
        {entries.length === 0 && <p className="empty">No managed entries. Add a keyword or allowed origin.</p>}
      </div>
      <div className="button-row"><button disabled={busy} onClick={save}>Save policy draft</button><button className="publish" disabled={busy} onClick={publish}>Sign and publish policy</button></div>
    </section>
  );
}
