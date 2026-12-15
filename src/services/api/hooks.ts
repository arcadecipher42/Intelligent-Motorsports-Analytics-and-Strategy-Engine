import { useEffect, useRef, useState } from 'react';
import type { ApiResult, BackendDataSource, DataOrigin } from './apiClient';

export interface QueryState<T> {
  data: T;
  /** 'LOADING' while the first answer for the current inputs is pending (data is then a placeholder). */
  origin: DataOrigin | 'LOADING';
  dataSource?: BackendDataSource;
  fallbackReason?: string;
  loading: boolean;
}

/**
 * Fetch from the backend (with demo fallback) whenever `deps` change.
 * `placeholder` supplies synchronous demo data used only until the first response arrives, so pages
 * need no null handling; `origin` tells the UI to label it as loading/demo.
 */
export function useApiQuery<T>(
  fetcher: () => Promise<ApiResult<T>>,
  deps: ReadonlyArray<unknown>,
  placeholder: () => T,
  opts: { debounceMs?: number; enabled?: boolean } = {},
): QueryState<T> {
  const [state, setState] = useState<QueryState<T>>(() => ({
    data: placeholder(),
    origin: 'LOADING',
    loading: true,
  }));
  const seq = useRef(0);
  const enabled = opts.enabled ?? true;

  useEffect(() => {
    if (!enabled) return;
    const id = ++seq.current;
    setState((s) => ({ ...s, loading: true }));
    const timer = window.setTimeout(() => {
      fetcher()
        .then((res) => {
          if (id !== seq.current) return; // a newer request superseded this one
          setState({
            data: res.data,
            origin: res.origin,
            dataSource: res.dataSource,
            fallbackReason: res.fallbackReason,
            loading: false,
          });
        })
        .catch((err: unknown) => {
          if (id !== seq.current) return;
          setState((s) => ({
            ...s,
            origin: 'MOCK',
            loading: false,
            fallbackReason: err instanceof Error ? err.message : 'Request failed',
          }));
        });
    }, opts.debounceMs ?? 0);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, enabled]);

  return state;
}
