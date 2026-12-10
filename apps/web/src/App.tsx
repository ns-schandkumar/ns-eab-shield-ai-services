import { useCallback, useEffect, useMemo, useState } from 'react';
import type { FormEvent } from 'react';

import {
  ApiError,
  shieldApi,
} from './api';
import type {
  Catalogue,
  CatalogueVersion,
  Release,
  SignedManifest,
} from './api';
import PolicyPanel from './PolicyPanel';
import { parseImportLines } from './ruleImport';

const DEFAULT_RULES = `||ads.example^$script,image
news.example##.sponsored-slot`;

export default function App() {
  const [catalogues, setCatalogues] = useState<Catalogue[]>([]);
  const [versions, setVersions] = useState<CatalogueVersion[]>([]);
  const [selectedCatalogueId, setSelectedCatalogueId] = useState('');
  const [selectedVersionId, setSelectedVersionId] = useState('');
  const [slug, setSlug] = useState('core-ads');
  const [displayName, setDisplayName] = useState('Core Ads');
  const [category, setCategory] = useState('ads');
  const [version, setVersion] = useState('2026.03.01.1');
  const [rulesText, setRulesText] = useState(DEFAULT_RULES);
  const [backendStatus, setBackendStatus] = useState('Checking');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('Connect to the local Shield API to begin.');
  const [error, setError] = useState('');
  const [release, setRelease] = useState<Release | null>(null);
  const [manifest, setManifest] = useState<SignedManifest | null>(null);

  const selectedCatalogue = useMemo(
    () => catalogues.find((item) => item.id === selectedCatalogueId),
    [catalogues, selectedCatalogueId],
  );
  const selectedVersion = useMemo(
    () => versions.find((item) => item.id === selectedVersionId),
    [versions, selectedVersionId],
  );

  const loadCatalogues = useCallback(async () => {
    const items = await shieldApi.listCatalogues();
    setCatalogues(items);
    return items;
  }, []);

  const loadVersions = useCallback(async (catalogueId: string, preferredVersionId?: string) => {
    const items = await shieldApi.listVersions(catalogueId);
    setVersions(items);
    setSelectedVersionId(preferredVersionId ?? items.at(-1)?.id ?? '');
    return items;
  }, []);

  useEffect(() => {
    void Promise.all([shieldApi.health(), loadCatalogues()])
      .then(() => {
        setBackendStatus('Connected');
        setMessage('Shield API is ready. Create or select a catalogue.');
      })
      .catch((reason: unknown) => {
        setBackendStatus('Offline');
        setError(reason instanceof Error ? reason.message : 'Unable to connect to Shield API');
      });
  }, [loadCatalogues]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (reason: unknown) {
      setError(reason instanceof ApiError ? `${reason.code}: ${reason.message}` : String(reason));
    } finally {
      setBusy(false);
    }
  }

  function createCatalogue(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      const created = await shieldApi.createCatalogue(slug, displayName, category);
      await loadCatalogues();
      setSelectedCatalogueId(created.id);
      setVersions([]);
      setSelectedVersionId('');
      setRelease(null);
      setManifest(null);
      setMessage(`Created ${created.display_name}.`);
    });
  }

  function selectCatalogue(catalogueId: string) {
    setSelectedCatalogueId(catalogueId);
    setRelease(null);
    setManifest(null);
    void run(async () => {
      await loadVersions(catalogueId);
      setMessage('Loaded catalogue versions.');
    });
  }

  function createVersion() {
    if (!selectedCatalogue) return;
    void run(async () => {
      const created = await shieldApi.createVersion(selectedCatalogue.id, version);
      await loadVersions(selectedCatalogue.id, created.id);
      setMessage(`Created draft ${created.version}.`);
    });
  }

  function importRules() {
    if (!selectedCatalogue || !selectedVersion) return;
    void run(async () => {
      const imports = parseImportLines(rulesText, selectedCatalogue.slug, selectedCatalogue.category);
      if (imports.length === 0) throw new Error('Add at least one non-comment filter rule.');
      await shieldApi.addImports(selectedVersion.id, imports);
      await loadVersions(selectedCatalogue.id, selectedVersion.id);
      setMessage(`Imported ${imports.length} rules into ${selectedVersion.version}.`);
    });
  }

  function validateVersion() {
    if (!selectedCatalogue || !selectedVersion) return;
    void run(async () => {
      await shieldApi.validateVersion(selectedVersion.id);
      await loadVersions(selectedCatalogue.id, selectedVersion.id);
      setMessage('Validation and platform compilation succeeded.');
    });
  }

  function publishRelease() {
    if (!selectedVersion) return;
    void run(async () => {
      const published = await shieldApi.publishRelease(selectedVersion.id);
      setRelease(published);
      setMessage(`Release ${published.release_sequence} is active.`);
    });
  }

  function fetchManifest() {
    if (!selectedCatalogue) return;
    void run(async () => {
      const signed = await shieldApi.getManifest(selectedCatalogue.slug);
      setManifest(signed);
      setMessage('Browser client received a signed Chromium manifest.');
    });
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">S</span><span>Shield <strong>AI</strong></span></div>
        <div className="nav-title">CONTROL PLANE</div>
        <a className="active" href="#catalogues">Catalogues</a>
        <a href="#workflow">Release workflow</a>
        <a href="#policies">Policy and allowlists</a>
        <a href="#client">Client verification</a>
        <div className="runtime-card">
          <span>RUNTIME ORDER</span>
          <strong>Traditional</strong><i>→</i><strong>ML</strong><i>→</i><strong>AI</strong>
          <small>Policy and cache first. No AI on every reload.</small>
        </div>
      </aside>

      <main>
        <header className="topbar">
          <div><span className="eyebrow">ENTERPRISE BROWSER</span><h1>Traditional Shield console</h1></div>
          <span className={`status ${backendStatus.toLowerCase()}`}><b />{backendStatus}</span>
        </header>

        <section className="metrics">
          <div><span>Catalogues</span><strong>{catalogues.length}</strong></div>
          <div><span>Versions</span><strong>{versions.length}</strong></div>
          <div><span>Selected state</span><strong>{selectedVersion?.state ?? 'None'}</strong></div>
          <div><span>Release</span><strong>{release ? `#${release.release_sequence}` : 'Not published'}</strong></div>
        </section>

        {message && <div className="notice success">{message}</div>}
        {error && <div className="notice error">{error}</div>}

        <section className="panel" id="catalogues">
          <div className="panel-heading"><div><span className="step-label">STEP 1</span><h2>Create or select a catalogue</h2></div></div>
          <form className="create-form" onSubmit={createCatalogue}>
            <label>Slug<input value={slug} onChange={(e) => setSlug(e.target.value)} required pattern="[a-z][a-z0-9-]*" /></label>
            <label>Display name<input value={displayName} onChange={(e) => setDisplayName(e.target.value)} required /></label>
            <label>Category<select value={category} onChange={(e) => setCategory(e.target.value)}><option>ads</option><option>trackers</option><option>annoyances</option><option>sponsored_content</option></select></label>
            <button disabled={busy} type="submit">Create catalogue</button>
          </form>
          <div className="catalogue-list">
            {catalogues.map((item) => (
              <button key={item.id} className={item.id === selectedCatalogueId ? 'catalogue selected' : 'catalogue'} onClick={() => selectCatalogue(item.id)}>
                <span className="catalogue-icon">{item.display_name.charAt(0)}</span>
                <span><strong>{item.display_name}</strong><small>{item.slug} · {item.category}</small></span>
                <em>{item.license_id}</em>
              </button>
            ))}
            {catalogues.length === 0 && <p className="empty">No catalogues yet. Create the first one above.</p>}
          </div>
        </section>

        <section className="panel" id="workflow">
          <div className="panel-heading"><div><span className="step-label">STEP 2</span><h2>Build and publish a filter-list version</h2></div>{selectedCatalogue && <span className="pill">{selectedCatalogue.slug}</span>}</div>
          {!selectedCatalogue ? <p className="empty">Select a catalogue to manage versions.</p> : <>
            <div className="version-row">
              <label>Version<input value={version} onChange={(e) => setVersion(e.target.value)} /></label>
              <button disabled={busy} onClick={createVersion}>Create draft</button>
              <label>Active draft<select value={selectedVersionId} onChange={(e) => setSelectedVersionId(e.target.value)}><option value="">Select version</option>{versions.map((item) => <option key={item.id} value={item.id}>{item.version} · {item.state} · {item.rules.length} rules</option>)}</select></label>
            </div>
            <label className="rules-label">Filter-list import<textarea value={rulesText} onChange={(e) => setRulesText(e.target.value)} spellCheck={false} /></label>
            <div className="button-row"><button disabled={busy || !selectedVersion || selectedVersion.state !== 'draft'} onClick={importRules}>Import rules</button><button className="secondary-button" disabled={busy || !selectedVersion || selectedVersion.state !== 'draft'} onClick={validateVersion}>Validate and compile</button><button className="publish" disabled={busy || !selectedVersion || selectedVersion.state !== 'validated'} onClick={publishRelease}>Sign and publish</button></div>
          </>}
        </section>

        <PolicyPanel />

        <section className="panel" id="client">
          <div className="panel-heading"><div><span className="step-label">STEP 3</span><h2>Verify the browser client payload</h2></div></div>
          <p>Fetch the same signed manifest and artifact metadata used by the Chromium bundle manager.</p>
          <button disabled={busy || !selectedCatalogue || !release} onClick={fetchManifest}>Fetch signed client manifest</button>
          {manifest && <pre>{JSON.stringify(manifest, null, 2)}</pre>}
        </section>
      </main>
    </div>
  );
}
