import type { MeetingSpot } from '../../api';

export type SavedPlace = Pick<MeetingSpot, 'name' | 'lat' | 'lon' | 'properties'>;
export const placeKey = (place: SavedPlace) => JSON.stringify([place.lat, place.lon, place.name?.trim() || '']);
export function snapshotPlace(place: SavedPlace): SavedPlace {
  return { name: place.name, lat: place.lat, lon: place.lon, properties: { ...place.properties } };
}
export function decodePlaces(raw: string | null): SavedPlace[] {
  if (!raw) return [];
  const data: unknown = JSON.parse(raw);
  if (!Array.isArray(data)) throw new Error('Invalid saved places');
  const seen = new Set<string>();
  return data.map((place: SavedPlace) => {
    if (!place || !Number.isFinite(place.lat) || Math.abs(place.lat) > 90 ||
        !Number.isFinite(place.lon) || Math.abs(place.lon) > 180 ||
        (place.name !== null && typeof place.name !== 'string') || !place.properties ||
        typeof place.properties !== 'object' || Array.isArray(place.properties) ||
        !Object.values(place.properties).every(value => typeof value === 'string')) throw new Error('Invalid saved place');
    return snapshotPlace(place);
  }).filter(place => { const key = placeKey(place); if (seen.has(key)) return false; seen.add(key); return true; });
}
