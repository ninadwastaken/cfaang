import { categories, meetingSorts, walkingLimits } from '../../api';
import type { Category, MeetingSort, WalkingLimit } from '../../api';
import { parseLocation } from './startingLocation';
import type { StartingLocation } from './startingLocation';
export interface SearchDraft {
  person1: StartingLocation;
  person2: StartingLocation;
  category: Category;
  sort: MeetingSort;
  maxWalk: WalkingLimit;
  openNow: boolean;
}
export function decodeSearch(raw: string | null): SearchDraft | null {
  if (!raw) return null;
  try {
    const data = JSON.parse(raw);
    if (data?.version !== 1 || !categories.includes(data.category) || !meetingSorts.includes(data.sort)) return null;
    const maxWalk = data.maxWalk === undefined ? null : data.maxWalk;
    if (!walkingLimits.includes(maxWalk)) return null;
    // Searches saved before the open-now filter default to any time.
    const openNow = data.openNow === undefined ? false : data.openNow;
    if (typeof openNow !== 'boolean') return null;
    const person1 = parseLocation(JSON.stringify(data.person1));
    const person2 = parseLocation(JSON.stringify(data.person2));
    return person1 && person2 ? { person1, person2, category: data.category, sort: data.sort, maxWalk, openNow } : null;
  } catch { return null; }
}
export function encodeSearch(draft: SearchDraft) {
  return JSON.stringify({ version: 1, ...draft });
}
