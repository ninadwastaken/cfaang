import type { MeetingResponse } from '../../api';
// Keep only the latest search in memory. Never persist starting points or results here.
let last: { key: string; data: MeetingResponse; time: number } | undefined;
export function cachedMeeting(key: string, now = Date.now()): MeetingResponse | undefined {
  return last?.key === key && now - last.time < 5 * 60 * 1000 ? last.data : undefined;
}
export function rememberMeeting(key: string, data: MeetingResponse, now = Date.now()) {
  last = { key, data, time: now };
}

export function clearMeetingCache() { last = undefined; }
