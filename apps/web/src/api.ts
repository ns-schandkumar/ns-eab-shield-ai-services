import type { FilterImport } from './ruleImport';

const API_BASE = import.meta.env.VITE_SHIELD_API_URL ?? 'http://127.0.0.1:8080';

export interface Catalogue {
  id: string;
  slug: string;
  display_name: string;
  category: string;
  description: string;
  license_id: string;
  status: string;
}

export interface Rule {
  rule_key: string;
  rule_type: string;
  action: string;
  category: string;
  pattern?: string;
  selector?: string;
  enabled: boolean;
}

export interface CatalogueVersion {
  id: string;
  catalogue_id: string;
  version: string;
  state: string;
  rules: Rule[];
}

export interface Release {
  id: string;
  release_sequence: number;
  state: string;
  channel: string;
}

export interface PolicyEntry {
  id?: string;
  entry_type: 'origin' | 'host_suffix' | 'url_prefix' | 'keyword' | 'rule_exception';
  value: string;
  normalized_value?: string;
  action: 'allow' | 'block' | 'hide' | 'candidate' | 'warn' | 'log';
  category: string;
  mandatory: boolean;
  reason: string;
  owner: string;
  enabled: boolean;
  keyword_spec?: {
    language: string;
    match: string;
    scopes: string[];
  };
}

export interface Policy {
  revision: number;
  state: string;
  document: Record<string, unknown>;
  entries: PolicyEntry[];
  signature?: { key_id: string; value: string };
}

export interface SignedManifest {
  manifest: {
    catalogue_id: string;
    version: string;
    platform: string;
    release_sequence: number;
  };
  signature: {
    algorithm: string;
    key_id: string;
    value: string;
  };
  artifacts: Array<{
    kind: string;
    sha256: string;
    size_bytes: number;
  }>;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      'X-Demo-Tenant': 'demo-tenant',
      'X-Demo-Role': 'tenant-admin',
      'X-Demo-Subject': 'hackathon-admin@example.com',
      ...init.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(
      body?.error?.message ?? `Request failed with status ${response.status}`,
      body?.error?.code ?? 'HTTP_ERROR',
    );
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export const shieldApi = {
  health: () => request<{ status: string }>('/healthz'),
  listCatalogues: () => request<Catalogue[]>('/v1/admin/catalogues'),
  createCatalogue: (slug: string, displayName: string, category: string) =>
    request<Catalogue>('/v1/admin/catalogues', {
      method: 'POST',
      body: JSON.stringify({
        slug,
        display_name: displayName,
        category,
        description: 'Hackathon-managed unwanted-content rules',
        license_id: 'Netskope-original',
      }),
    }),
  listVersions: (catalogueId: string) =>
    request<CatalogueVersion[]>(`/v1/admin/catalogues/${catalogueId}/versions`),
  createVersion: (catalogueId: string, version: string) =>
    request<CatalogueVersion>(`/v1/admin/catalogues/${catalogueId}/versions`, {
      method: 'POST',
      body: JSON.stringify({ version }),
    }),
  addImports: (versionId: string, imports: FilterImport[]) =>
    request<{ rule_count: number }>(`/v1/admin/catalogue-versions/${versionId}/rules:batch`, {
      method: 'PUT',
      body: JSON.stringify({ rules: [], imports }),
    }),
  validateVersion: (versionId: string) =>
    request<{ state: string; artifact_ids: string[] }>(
      `/v1/admin/catalogue-versions/${versionId}:validate`,
      { method: 'POST' },
    ),
  publishRelease: (versionId: string) =>
    request<Release>('/v1/admin/releases', {
      method: 'POST',
      body: JSON.stringify({
        catalogue_version_id: versionId,
        channel: 'stable',
        rollout_percentage: 100,
        target_spec: {
          tenant_ids: ['demo-tenant'],
          platforms: ['chromium', 'ios'],
        },
        idempotency_key: `web-${versionId}-${crypto.randomUUID()}`,
      }),
    }),
  getManifest: (slug: string) =>
    request<SignedManifest>(
      `/v1/client/catalogues/${slug}/manifest?channel=stable&platform=chromium&current_version=0`,
    ),
  getDraftPolicy: () => request<Policy>('/v1/admin/policies/draft'),
  getCurrentPolicy: () => request<Policy>('/v1/admin/policies/current'),
  savePolicy: (entries: PolicyEntry[]) =>
    request<Policy>('/v1/admin/policies/draft', {
      method: 'PUT',
      body: JSON.stringify({
        document: {
          mode: 'custom',
          categories: {
            ads: { enabled: true, action: 'block' },
            trackers: { enabled: true, action: 'block' },
            sponsored_content: { enabled: true, action: 'hide' },
          },
          ml: { enabled: true, minimum_confidence: 0.92 },
          ai: { enabled: true, local_first: true, cloud_fallback: false },
        },
        entries,
      }),
    }),
  publishPolicy: () =>
    request<Policy>('/v1/admin/policies/draft:publish', { method: 'POST' }),
};
