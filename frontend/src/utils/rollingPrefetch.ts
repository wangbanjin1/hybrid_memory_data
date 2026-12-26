import { req } from '../api';

type CacheEntry<T> = {
  data?: T;
  promise?: Promise<T>;
};

const cache = new Map<string, CacheEntry<any>>();

function getOrFetch<T>(key: string, fetcher: () => Promise<T>): Promise<T> {
  const existing = cache.get(key);
  if (existing?.data !== undefined) {
    return Promise.resolve(existing.data as T);
  }
  if (existing?.promise) {
    return existing.promise as Promise<T>;
  }
  const promise = fetcher()
    .then((data) => {
      cache.set(key, { data });
      return data;
    })
    .catch((err) => {
      cache.delete(key);
      throw err;
    });
  cache.set(key, { promise });
  return promise;
}

export function getCachedSync<T>(key: string): T | null {
  const existing = cache.get(key);
  return existing?.data !== undefined ? (existing.data as T) : null;
}

export function clearRollingPrefetchCache() {
  cache.clear();
}

export function fetchValueMetrics<T>(mode: 'all' | 'use_llm' | 'dry_run' = 'all'): Promise<T> {
  const qs = mode === 'all' ? '' : `?mode=${mode}`;
  return getOrFetch<T>(`value-metrics:${mode}`, () => req<T>(`/api/rolling/value-metrics${qs}`));
}

export function fetchTaskCoverage<T>(mode: 'all' | 'use_llm' | 'dry_run' = 'all'): Promise<T> {
  const qs = mode === 'all' ? '' : `?mode=${mode}`;
  return getOrFetch<T>(`task-coverage:${mode}`, () => req<T>(`/api/rolling/task-coverage${qs}`));
}

export function fetchTagFacets<T>(): Promise<T> {
  return getOrFetch<T>('tag-facets:all', () => req<T>('/api/rolling/tag-facets'));
}

export function fetchDefaultTagSearch<T>(target: 'all' | 'cases' | 'events' = 'all'): Promise<T> {
  return getOrFetch<T>(`tag-search:${target}:default`, () =>
    req<T>('/api/rolling/search?offset=0', {
      method: 'POST',
      body: JSON.stringify({ target, label_filters: {} }),
    }),
  );
}

/** Silently warm rolling value, 65-task coverage, and tag-extraction caches upon app entry. */
export function prefetchRollingWorkspace() {
  void Promise.allSettled([
    fetchValueMetrics('all'),
    fetchTaskCoverage('all'),
    fetchTagFacets(),
    fetchDefaultTagSearch('all'),
  ]);
}
