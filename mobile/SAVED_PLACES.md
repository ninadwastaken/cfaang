# Saved meeting places

Use **Save this place** on a list result or the selected map result. Open
**Saved places** from home or results to share, get destination-only Google Maps
directions, or remove a bookmark. Bookmarks stay on this device using the existing
AsyncStorage dependency; uninstalling or clearing app storage removes them.

Saved records contain only the name, coordinates, and source place properties.
Walking estimates, fairness, starting points, and search distances are not stored
with bookmarks. Details are snapshots and may be outdated. No account or backend
changes are required. Storage failures show a retry action; failed restores block
bookmark changes so an unread collection is not overwritten.

The latest successful search is reused in memory for up to five minutes for
identical inputs. Refresh results bypasses that cache. Navigating to saved places
and back keeps the results screen, map/list choice, and selection on the stack.
Nothing from the results cache is persisted across app restarts.

## Manual checks on iOS and Android

- Search, save a list result, switch to map, and check the matching bookmark state.
- Open saved places from results, share or open directions, then return. Confirm
  results, view choice, and selected marker remain available.
- Restart the app and confirm bookmarks survive. Remove one and restart again.
- Change starting points or walking limit and confirm a different search runs.
- Refresh results and confirm a new request runs, including retry after a failure.
- Check no-results guidance and the empty saved collection.
- Simulate storage read/write failures and verify retry restores normal behavior.

Automated checks cover record validation, deduplication, excluding search fields,
cache input matching and expiry, plus the existing mobile regression suite.
