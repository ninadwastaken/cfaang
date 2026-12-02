# Walking-time filter

Choose Unlimited, 15, 30, or 45 minutes on the home or results screen.
The limit applies to each person's rough walking estimate. It is a formula
based on straight-line distance, not a route planner, accessibility guarantee,
or transit time. Unlimited omits `max_walk`; other choices send it to `/meet`.
The selected limit remains active during sorting, retries, and the backend's
automatic search widening. Results offer a Remove walking limit action when
no places match. This does not imply that the same area has no places at all.

The limit is saved locally with starting points, category, and sort. Older saved
searches without the field restore as Unlimited; Reset saved search also restores
Unlimited. The storage key and schema version remain compatible with existing
version-1 searches. Invalid stored limits trigger the normal defaults fallback.

Manual check with imported places and an updated backend:
1. Choose two starting points, a category, and a 15-minute limit; search.
2. Change sorting and retry after a network error; confirm the limit remains.
3. Try far-apart points; check the limited empty state and Remove walking limit.
4. Choose 30 minutes, close and reopen the app, and check the restored choice.
5. Reset saved search, reopen again, and confirm Unlimited.

No backend changes or new dependencies are required. An older deployed backend
that ignores `max_walk` must be updated before relying on the filter.
