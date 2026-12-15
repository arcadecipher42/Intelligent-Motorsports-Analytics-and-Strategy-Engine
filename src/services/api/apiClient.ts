/**
 * API client with automatic demo fallback.
 *
 * Every call resolves to an ApiResult that says where the data came from:
 *   - origin 'API'  : the FastAPI backend answered (dataSource tells real vs synthetic demo data)
 *   - origin 'MOCK' : the backend was unavailable/unusable, so the local demo data was used
 * Pages show this explicitly (see DataSourceBanner) so demo data is never mistaken for real data.
 */
export type DataOrigin = 'API' | 'MOCK';
export type BackendDataSource = 'real' | 'synthetic' | 'mixed';

export interface ApiResult<T> {
  data: T;
  origin: DataOrigin;
  dataSource?: BackendDataSource;
  /** Why the local demo data was used (only when origin === 'MOCK'). */
  fallbackReason?: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly code?: string,
  ) {
    super(message);
  }
}

export interface ApiClientConfig {
  baseUrl: string;
  /** When true, the backend is never contacted (VITE_USE_MOCK=true). */
  forceMock: boolean;
  /** Fall back to local demo data when the backend cannot answer. */
  useMockFallback: boolean;
  timeoutMs: number;
}

export const defaultApiConfig: ApiClientConfig = {
  baseUrl: (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000').replace(/\/$/, ''),
  forceMock: import.meta.env.VITE_USE_MOCK === 'true',
  useMockFallback: true,
  timeoutMs: 20000,
};

type Query = Record<string, string | number | boolean | undefined | null>;

export function toQuery(params?: Query): string {
  if (!params) return '';
  const parts = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null && v !== '')
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`);
  return parts.length ? `?${parts.join('&')}` : '';
}

export class ApiClient {
  private readonly config: ApiClientConfig;
  private lastOrigin: DataOrigin = 'MOCK';
  /** After a network failure we skip the backend briefly so every widget does not wait for a timeout. */
  private unreachableUntil = 0;

  constructor(config: ApiClientConfig = defaultApiConfig) {
    this.config = config;
  }

  /** Origin of the most recent call. */
  get mode(): DataOrigin {
    return this.lastOrigin;
  }

  get baseUrl(): string {
    return this.config.baseUrl;
  }

  get forceMock(): boolean {
    return this.config.forceMock;
  }

  /** Mark the backend reachable again (e.g. after the user presses "retry"). */
  resetBackoff(): void {
    this.unreachableUntil = 0;
  }

  private fallback<T>(mock: () => T, reason: string): ApiResult<T> {
    this.lastOrigin = 'MOCK';
    return { data: mock(), origin: 'MOCK', fallbackReason: reason };
  }

  async request<T>(
    method: 'GET' | 'POST',
    endpoint: string,
    mockResolver: () => T,
    opts: { query?: Query; body?: unknown; allowFallback?: boolean } = {},
  ): Promise<ApiResult<T>> {
    const allowFallback = opts.allowFallback ?? this.config.useMockFallback;
    if (this.config.forceMock) {
      return this.fallback(mockResolver, 'Backend disabled (VITE_USE_MOCK=true)');
    }
    if (Date.now() < this.unreachableUntil && allowFallback) {
      return this.fallback(mockResolver, 'Backend unreachable (retrying shortly)');
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.config.timeoutMs);
    try {
      const res = await fetch(`${this.config.baseUrl}${endpoint}${toQuery(opts.query)}`, {
        method,
        signal: controller.signal,
        headers: {
          Accept: 'application/json',
          ...(method === 'POST' ? { 'Content-Type': 'application/json' } : {}),
        },
        body: method === 'POST' ? JSON.stringify(opts.body ?? {}) : undefined,
      });
      if (!res.ok) {
        let detail = `${res.status} ${res.statusText}`;
        let code: string | undefined;
        try {
          const j = await res.json();
          if (j?.detail) detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
          code = j?.code;
        } catch {
          /* non-JSON error body */
        }
        throw new ApiError(detail, res.status, code);
      }
      const json = (await res.json()) as T;
      this.lastOrigin = 'API';
      const ds = (json as { dataSource?: BackendDataSource } | null)?.dataSource;
      return { data: json, origin: 'API', dataSource: ds };
    } catch (err) {
      const isApi = err instanceof ApiError;
      if (!isApi) this.unreachableUntil = Date.now() + 15000; // network error / timeout
      const reason = isApi
        ? `Backend: ${(err as ApiError).message}`
        : `Backend unreachable at ${this.config.baseUrl}`;
      if (!allowFallback) throw err;
      return this.fallback(mockResolver, reason);
    } finally {
      clearTimeout(timer);
    }
  }

  get<T>(endpoint: string, mockResolver: () => T, query?: Query): Promise<ApiResult<T>> {
    return this.request('GET', endpoint, mockResolver, { query });
  }

  post<TReq, TRes>(endpoint: string, body: TReq, mockResolver: (payload: TReq) => TRes): Promise<ApiResult<TRes>> {
    return this.request('POST', endpoint, () => mockResolver(body), { body });
  }

  /** WebSocket URL for the live-replay stream. */
  wsUrl(path: string, query?: Query): string {
    return `${this.config.baseUrl.replace(/^http/, 'ws')}${path}${toQuery(query)}`;
  }
}

export const apiClient = new ApiClient();
