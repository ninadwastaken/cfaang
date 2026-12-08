import AsyncStorage from '@react-native-async-storage/async-storage';
import { createContext, useContext, useEffect, useRef, useState, ReactNode } from 'react';
import { decodePlaces, placeKey, SavedPlace, snapshotPlace } from '../utils/savedPlaces';

const KEY = '@meet-me/saved-places-v1';
const Context = createContext<{ places: SavedPlace[]; ready: boolean; error: string; toggle: (place: SavedPlace) => void; retry: () => void } | null>(null);
export function SavedPlacesProvider({ children }: { children: ReactNode }) {
  const [places, setPlaces] = useState<SavedPlace[]>([]);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const writes = useRef(Promise.resolve());
  useEffect(() => {
    let active = true;
    AsyncStorage.getItem(KEY).then(raw => {
      const restored = decodePlaces(raw);
      if (active) { setPlaces(restored); setReady(true); setError(''); }
    }).catch(() => { if (active) setError('Could not restore saved places. Retry before making changes.'); });
    return () => { active = false; };
  }, [attempt]);
  function toggle(place: SavedPlace) {
    if (!ready) return;
    setPlaces(current => {
      const key = placeKey(place);
      return current.some(item => placeKey(item) === key)
        ? current.filter(item => placeKey(item) !== key) : [snapshotPlace(place), ...current];
    });
  }
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!ready) return;
    let active = true;
    writes.current = writes.current.catch(() => {}).then(() => AsyncStorage.setItem(KEY, JSON.stringify(places)));
    writes.current.then(() => { if (active) setError(''); }).catch(() => {
      if (active) setError('Could not save places on this device. Changes are available for this session. Retry to save again.');
    });
    return () => { active = false; };
  }, [places, ready, revision]);
  return <Context.Provider value={{ places, ready, error, toggle, retry: () => { if (ready) setRevision(value => value + 1); else setAttempt(value => value + 1); } }}>{children}</Context.Provider>;
}
export function useSavedPlaces() {
  const value = useContext(Context);
  if (!value) throw new Error('SavedPlacesProvider is required.');
  return value;
}
