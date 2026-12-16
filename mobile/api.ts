const API_URL = process.env.EXPO_PUBLIC_API_URL?.trim().replace(/\/+$/, '');
export const categories = ['Cafés', 'Parks', 'Museums', 'Restaurants', 'Bars', 'Libraries', 'Galleries'] as const;
export type Category = typeof categories[number];
const filters: Record<Category, { category: string; type: string }> = {
  Cafés: { category: 'amenity', type: 'cafe' },
  Parks: { category: 'leisure', type: 'park' },
  Museums: { category: 'tourism', type: 'museum' },
  Restaurants: { category: 'amenity', type: 'restaurant' },
  Bars: { category: 'amenity', type: 'bar' },
  Libraries: { category: 'amenity', type: 'library' },
  Galleries: { category: 'tourism', type: 'gallery' },
};
export const categoryPlaceNames: Record<Category, string> = {
  Cafés: 'café', Parks: 'park', Museums: 'museum', Restaurants: 'restaurant',
  Bars: 'bar', Libraries: 'library', Galleries: 'gallery',
};
export const meetingSorts = ['fair', 'closest'] as const;
export type MeetingSort = typeof meetingSorts[number];
export const walkingLimits = [null, 15, 30, 45] as const;
export type WalkingLimit = typeof walkingLimits[number];
export interface Point { lat: number; lon: number }
export interface MeetingSpot extends Point {
  name: string | null;
  dist_1: number;
  dist_2: number;
  dist_mid: number;
  gap: number;
  walk_min_1?: number;
  walk_min_2?: number;
  open_now?: boolean | null;
  properties: Record<string, string>;
}
export interface MeetingResponse { midpoint: Point; radius: number; Spots: MeetingSpot[]; count: number }

export interface Session { token: string; username: string; expiresAt: number; }
let session: Session | null = null;
const sessionListeners = new Set<() => void>();
export const getSession = () => session;
export function subscribeSession(listener: () => void) {
  sessionListeners.add(listener);
  return () => { sessionListeners.delete(listener); };
}
export function clearSession() {
  session = null;
  sessionListeners.forEach(listener => listener());
}
function setSession(value: Session) {
  session = value;
  sessionListeners.forEach(listener => listener());
}

async function request(path: string, signal?: AbortSignal, init: RequestInit = {}, protectedRequest = false): Promise<unknown> {
  if (!API_URL) throw new Error('EXPO_PUBLIC_API_URL is not configured.');
  const activeSession = session;
  if (protectedRequest && (!activeSession || activeSession.expiresAt <= Date.now())) {
    clearSession();
    throw new Error('Sign in to search for meeting places.');
  }
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener('abort', abort, { once: true });
  if (signal?.aborted) controller.abort();
  let timedOut = false;
  const timeout = setTimeout(() => { timedOut = true; controller.abort(); }, 10000);
  try {
    const response = await fetch(`${API_URL}${path}`, { ...init, headers: {
      ...(init.body ? { 'Content-Type': 'application/json' } : {}),
      ...(protectedRequest && activeSession ? { Authorization: `Bearer ${activeSession.token}` } : {}),
    }, signal: controller.signal });
    if (!response.ok) {
      if (protectedRequest && (response.status === 401 || response.status === 403) && session === activeSession) {
        clearSession();
      }
      const body = await response.json().catch(() => null);
      throw new Error(body && typeof body.message === 'string' ? body.message : `API returned status ${response.status}.`);
    }
    return await response.json();
  } catch (error) {
    if (timedOut) throw new Error('Connection timed out. Check the API address and server.');
    if (signal?.aborted) throw error;
    if (error instanceof TypeError) throw new Error('Unable to reach Meet Me. Check your connection and the API server.');
    throw error;
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener('abort', abort);
  }
}
export async function checkHealth(signal?: AbortSignal): Promise<string> {
  const data = await request('/health', signal) as { status?: unknown } | null;
  if (data?.status !== 'ok') throw new Error('The API returned an unexpected health response.');
  return data.status;
}
export async function checkReadiness(signal?: AbortSignal): Promise<string> {
  const data = await request('/ready', signal) as { status?: unknown } | null;
  if (data?.status !== 'ok') throw new Error('The API returned an unexpected database readiness response.');
  return data.status;
}
function isPoint(value: unknown): value is Point {
  if (!value || typeof value !== 'object') return false;
  const point = value as Point;
  return Number.isFinite(point.lat) && Math.abs(point.lat) <= 90 && Number.isFinite(point.lon) && Math.abs(point.lon) <= 180;
}
export async function getMeetingSpots(person1: Point, person2: Point, category: Category,
  radius = 5000, signal?: AbortSignal, sort: MeetingSort = 'fair', maxWalk?: number | null,
  openNow = false): Promise<MeetingResponse> {
  if (!meetingSorts.includes(sort)) throw new Error('Choose a valid meeting sort option.');
  if (!isPoint(person1) || !isPoint(person2)) throw new Error('Choose two valid starting locations.');
  if (!Number.isFinite(radius) || radius <= 0 || radius > 10000) throw new Error('Search radius must be between 1 and 10000 meters.');
  if (maxWalk != null && (!Number.isFinite(maxWalk) || maxWalk <= 0)) throw new Error('Walking limit must be a positive number of minutes.');
  const query = new URLSearchParams({ lat1: String(person1.lat), lon1: String(person1.lon),
    lat2: String(person2.lat), lon2: String(person2.lon), ...filters[category], radius: String(radius), limit: '50', sort });
  if (maxWalk != null) query.set('max_walk', String(maxWalk));
  if (openNow) query.set('open_now', 'true');
  const data = await request(`/meet?${query}`, signal, {}, true) as MeetingResponse | null;
  if (!data || !Number.isFinite(data.radius) || data.radius <= 0 ||
      (maxWalk == null && data.radius < radius) || data.radius > 10000 ||
      !isPoint(data.midpoint) || !Array.isArray(data.Spots) || data.count !== data.Spots.length ||
      !data.Spots.every(spot => isPoint(spot) && (spot.name === null || typeof spot.name === 'string') &&
        [spot.dist_1, spot.dist_2, spot.dist_mid, spot.gap].every(distance => Number.isFinite(distance) && distance >= 0) &&
        [spot.walk_min_1, spot.walk_min_2].every(minutes => minutes === undefined || (Number.isInteger(minutes) && minutes >= 0)) &&
        (spot.open_now === undefined || spot.open_now === null || typeof spot.open_now === 'boolean') &&
        spot.properties && typeof spot.properties === 'object')) {
    throw new Error('The API returned unexpected meeting results.');
  }
  return data;
}

export async function signIn(username: string, password: string): Promise<void> {
  const data = await request('/token', undefined, { method: 'POST', body: JSON.stringify({ username: username.trim(), password, name: 'Meet Me app' }) }) as { access_token?: unknown; expires_at?: unknown; token_type?: unknown } | null;
  const expiresAt = typeof data?.expires_at === 'string' ? Date.parse(data.expires_at) : NaN;
  if (!data || typeof data.access_token !== 'string' || !data.access_token.trim() || data.token_type !== 'Bearer' || !Number.isFinite(expiresAt) || expiresAt <= Date.now()) throw new Error('The API returned an invalid sign-in response.');
  setSession({ token: data.access_token, username: username.trim(), expiresAt });
}
export async function registerAccount(username: string, password: string): Promise<void> {
  await request('/register', undefined, { method: 'POST', body: JSON.stringify({ username: username.trim(), password }) });
}
export async function signOut(): Promise<void> {
  try { if (session) await request('/token', undefined, { method: 'DELETE' }, true); }
  finally { clearSession(); }
}
