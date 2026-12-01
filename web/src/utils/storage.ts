import type { CoupleMarksState, SyncConfig } from '../types';

const MARKS_KEY = 'alquileres_caba_marks_v1';
const SYNC_KEY = 'alquileres_caba_sync_v1';
const SCROLL_KEY = 'alquileres_caba_scroll_v1';

export function loadMarks(): CoupleMarksState {
  try {
    const raw = localStorage.getItem(MARKS_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        favorites: Array.isArray(parsed.favorites) ? parsed.favorites : [],
        discarded: Array.isArray(parsed.discarded) ? parsed.discarded : [],
        maxBudgetArs:
          typeof parsed.maxBudgetArs === 'number' && parsed.maxBudgetArs >= 200_000
            ? parsed.maxBudgetArs
            : undefined,
        updatedAt: typeof parsed.updatedAt === 'string' ? parsed.updatedAt : '',
      };
    }
  } catch {
    // ignore corrupted localStorage
  }
  return { favorites: [], discarded: [], updatedAt: '' };
}

export function saveMarks(state: CoupleMarksState): void {
  try {
    localStorage.setItem(MARKS_KEY, JSON.stringify(state));
  } catch {
    // ignore storage quota errors
  }
}

export function loadSyncConfig(): SyncConfig {
  try {
    const raw = localStorage.getItem(SYNC_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        endpointUrl: typeof parsed.endpointUrl === 'string' ? parsed.endpointUrl : '',
        pin: typeof parsed.pin === 'string' ? parsed.pin : '',
      };
    }
  } catch {
    // ignore
  }
  return { endpointUrl: '', pin: '' };
}

export function saveSyncConfig(cfg: SyncConfig): void {
  try {
    localStorage.setItem(SYNC_KEY, JSON.stringify(cfg));
  } catch {
    // ignore
  }
}

export function saveScrollPosition(tab: string, cardId: string): void {
  try {
    sessionStorage.setItem(
      SCROLL_KEY,
      JSON.stringify({ y: window.scrollY, tab, cardId, ts: Date.now() })
    );
  } catch {
    // ignore
  }
}

export function consumeScrollPosition(): { y: number; tab: string; cardId: string } | null {
  try {
    const raw = sessionStorage.getItem(SCROLL_KEY);
    if (!raw) return null;
    sessionStorage.removeItem(SCROLL_KEY);
    const parsed = JSON.parse(raw);
    if (typeof parsed.y === 'number') {
      return parsed;
    }
  } catch {
    // ignore
  }
  return null;
}

export async function pullRemoteMarks(cfg: SyncConfig): Promise<CoupleMarksState | null> {
  if (!cfg.endpointUrl || !cfg.pin) return null;
  const url = `${cfg.endpointUrl}?pin=${encodeURIComponent(cfg.pin)}`;
  const resp = await fetch(url, { method: 'GET' });
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  const data = await resp.json();
  if (data && data.ok && data.state) {
    return {
      favorites: Array.isArray(data.state.favorites) ? data.state.favorites : [],
      discarded: Array.isArray(data.state.discarded) ? data.state.discarded : [],
      maxBudgetArs:
        typeof data.state.maxBudgetArs === 'number' && data.state.maxBudgetArs >= 200_000
          ? data.state.maxBudgetArs
          : undefined,
      updatedAt: typeof data.state.updatedAt === 'string' ? data.state.updatedAt : '',
    };
  }
  if (data && data.error) {
    throw new Error(String(data.error));
  }
  return null;
}

export async function pushRemoteMarks(cfg: SyncConfig, state: CoupleMarksState): Promise<void> {
  if (!cfg.endpointUrl || !cfg.pin) return;
  const resp = await fetch(cfg.endpointUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'text/plain;charset=utf-8' },
    body: JSON.stringify({ pin: cfg.pin, state }),
  });
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  const data = await resp.json().catch(() => null);
  if (data && data.error) throw new Error(String(data.error));
}

export function mergeMarks(local: CoupleMarksState, remote: CoupleMarksState): CoupleMarksState {
  if (!remote.updatedAt) return local;
  if (!local.updatedAt) return remote;
  return remote.updatedAt >= local.updatedAt ? remote : local;
}

export function encodeShareFragment(cfg: SyncConfig, marks: CoupleMarksState): string {
  const payload = cfg.endpointUrl && cfg.pin
    ? { sync: cfg }
    : { marks };
  const json = JSON.stringify(payload);
  const b64 = btoa(unescape(encodeURIComponent(json)));
  return `#pair=${b64}`;
}

export function decodeShareFragment(hash: string): { sync?: SyncConfig; marks?: CoupleMarksState } | null {
  if (!hash.startsWith('#pair=')) return null;
  try {
    const b64 = hash.slice(6);
    const json = decodeURIComponent(escape(atob(b64)));
    return JSON.parse(json);
  } catch {
    return null;
  }
}
