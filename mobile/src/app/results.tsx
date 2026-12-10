import { cachedMeeting, rememberMeeting } from '../utils/meetingCache';
import SavedPlacesLink from '../components/SavedPlacesLink';
import { useEffect, useMemo, useState } from 'react';
import { router, useLocalSearchParams } from 'expo-router';
import { ActivityIndicator, Pressable, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { categories, categoryPlaceNames, getMeetingSpots, MeetingResponse } from '../../api';
import { colors, ui } from '../components/ui';
import { parseLocation } from '../utils/startingLocation';
import { findLandmark } from '../data/landmarks';
import { openStatus, placeDetails, walkingEstimate } from '../utils/placeDetails';
import MeetingMap from '../components/MeetingMap';
import DirectionsButton from '../components/DirectionsButton';
import { useSearch } from '../state/SearchProvider';
import SharePlaceButton from '../components/SharePlaceButton';
import WalkingLimitSelector from '../components/WalkingLimitSelector';
import OpenNowToggle from '../components/OpenNowToggle';
import SavePlaceButton from '../components/SavePlaceButton';
import PlaceDetails from '../components/PlaceDetails';

type SearchState = { status: 'loading' } | { status: 'error'; message: string } | { status: 'success'; data: MeetingResponse };

export default function Results() {
  const params = useLocalSearchParams<{ from?: string; to?: string; category?: string }>();
  return <MeetingResults key={`${params.from}:${params.to}:${params.category}`} params={params} />;
}

function MeetingResults({ params }: { params: { from?: string; to?: string; category?: string } }) {
  const person1 = useMemo(() => parseLocation(params.from) ?? findLandmark(params.from), [params.from]);
  const person2 = useMemo(() => parseLocation(params.to) ?? findLandmark(params.to), [params.to]);
  const category = categories.find(value => value === params.category);
  const [view, setView] = useState<'list' | 'map'>('list');
  const [selected, setSelected] = useState(0);
  const { draft, setDraft } = useSearch();
  const sort = draft.sort;
  const maxWalk = draft.maxWalk ?? null;
  const openNow = draft.openNow ?? false;
  const radius = 5000;
  const cacheKey = JSON.stringify([person1, person2, category, sort, maxWalk, openNow, radius]);
  const [attempt, setAttempt] = useState(0);
  const [searchState, setState] = useState<SearchState>({ status: 'loading' });
  const valid = !!person1 && !!person2 && !!category;
  const state: SearchState = valid ? searchState : { status: 'error', message: 'Choose two starting points and a category to find meeting spots.' };
  const searchedRadius = state.status === 'success' ? state.data.radius : radius;
  useEffect(() => {
    if (!person1 || !person2 || !category) {
      return;
    }
    const cached = attempt === 0 ? cachedMeeting(cacheKey) : undefined;
    const controller = new AbortController();
    (cached ? Promise.resolve(cached) : getMeetingSpots(person1, person2, category, radius, controller.signal, sort, maxWalk, openNow))
      .then(data => { if (!controller.signal.aborted) { if (!cached) rememberMeeting(cacheKey, data); setState({ status: 'success', data }); } })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setState({ status: 'error', message: error instanceof Error ? error.message : 'Could not load meeting spots.' });
      });
    return () => controller.abort();
  }, [person1, person2, category, radius, attempt, sort, maxWalk, openNow, cacheKey]);
  function edit() {
    if (router.canGoBack()) router.back();
    else router.replace('/');
  }
  return <SafeAreaView edges={['bottom', 'left', 'right']} style={ui.screen}>
    <ScrollView contentContainerStyle={ui.content}>
      <SavedPlacesLink />
          <Text style={ui.eyebrow}>MEETING SPOTS{category ? ` · ${category.toUpperCase()}` : ''}</Text>
      <Text style={ui.title}>Make time{'\n'}to meet.</Text>
      {valid && <Text style={ui.body}>{person1.name} ↔ {person2.name}</Text>}
      <View style={ui.notice}><Text style={ui.noticeText}>Places near your geographic midpoint. Distances and differences measure straight lines. Rough walking times use a simple distance formula, not actual routes or transit schedules. Place details may be incomplete or outdated.</Text></View>
      {valid && <Text style={ui.body}>{state.status === 'success' ? 'Searched' : 'Starting search'} within {Number((searchedRadius / 1000).toFixed(2))} km of your midpoint.</Text>}
      {valid && <View style={{ gap: 10 }}>
        <Text style={ui.label}>Sort recommendations</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {([{ value: 'fair', label: 'Fairest' }, { value: 'closest', label: 'Closest to midpoint' }] as const).map(option =>
            <Pressable key={option.value} accessibilityRole="button" accessibilityState={{ selected: sort === option.value }}
              style={[ui.button, { flexGrow: 1, backgroundColor: sort === option.value ? colors.green : '#E5EBDD' }]}
              onPress={() => {
                if (sort === option.value) return;
                setState({ status: 'loading' });
                setDraft(current => ({ ...current, sort: option.value }));
              }}>
              <Text style={[ui.buttonText, { color: sort === option.value ? '#FFFFFF' : colors.green }]}>{option.label}</Text>
            </Pressable>)}
        </View>
        <Text style={ui.body}>
          {sort === 'fair'
            ? 'Fairest prioritizes a shorter straight-line distance for the person farther away. Ties favor a smaller distance difference.'
            : 'Closest to midpoint orders places by their straight-line distance from your geographic midpoint.'}
        </Text>
      </View>}
      {valid && <WalkingLimitSelector value={maxWalk} onChange={limit => {
        setState({ status: 'loading' });
        setSelected(0);
        setDraft(current => ({ ...current, maxWalk: limit }));
      }} />}
      {valid && <OpenNowToggle value={openNow} onChange={value => {
        setState({ status: 'loading' });
        setSelected(0);
        setDraft(current => ({ ...current, openNow: value }));
      }} />}
      <View accessibilityLiveRegion="polite" style={{ gap: 20 }}>
        {state.status === 'loading' && <View style={ui.card}><ActivityIndicator color={colors.green} /><Text style={ui.body}>Finding places for both of you…</Text></View>}
        {state.status === 'error' && <View style={ui.card}>
          <Text accessibilityRole="alert" style={ui.error}>{state.message}</Text>
          {valid && <Pressable accessibilityRole="button" style={ui.button} onPress={() => { setState({ status: 'loading' }); setAttempt(value => value + 1); }}><Text style={ui.buttonText}>Try again</Text></Pressable>}
        </View>}
        {state.status === 'success' && <>
          <Text style={ui.body}>Results are kept for up to five minutes while you browse. Refresh to check for updates.</Text>
          <Pressable accessibilityRole="button" style={ui.button} onPress={() => { setState({ status: 'loading' }); setAttempt(value => value + 1); }}><Text style={ui.buttonText}>Refresh results</Text></Pressable>
          <Text style={ui.label}>{state.data.count} {state.data.count === 1 ? 'place' : 'places'} found</Text>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            {(['list', 'map'] as const).map(mode => <Pressable key={mode} accessibilityRole="button" accessibilityState={{ selected: view === mode }}
              style={[ui.button, { flex: 1, backgroundColor: view === mode ? colors.green : '#E5EBDD' }]}
              onPress={() => setView(mode)}>
              <Text style={[ui.buttonText, { color: view === mode ? '#FFFFFF' : colors.green }]}>{mode === 'list' ? 'List' : 'Map'}</Text>
            </Pressable>)}
          </View>
          {view === 'map' && person1 && person2 && <MeetingMap person1={person1} person2={person2} data={state.data} selected={Math.min(selected, Math.max(state.data.Spots.length - 1, 0))} onSelect={setSelected} />}

          {state.data.Spots.length === 0 && <View style={ui.card}>
            <Text style={ui.label}>{maxWalk === null ? 'No places found nearby' : `No places found within ${maxWalk} minutes for both people`}</Text>
            <Text style={ui.body}>{openNow ? 'Open now is on, so places whose listed hours say they are closed are hidden. ' : ''}{maxWalk === null
              ? 'Try another category or choose starting points closer together. The search has already expanded automatically where possible.'
              : 'Try a longer walking limit, remove the limit, change category, or choose closer starting points. Estimates do not account for actual routes.'}</Text>
            {maxWalk !== null && <Pressable accessibilityRole="button" style={ui.button} onPress={() => {
              setState({ status: 'loading' });
              setDraft(current => ({ ...current, maxWalk: null }));
            }}><Text style={ui.buttonText}>Remove walking limit</Text></Pressable>}
            {openNow && <Pressable accessibilityRole="button" style={ui.button} onPress={() => {
              setState({ status: 'loading' });
              setDraft(current => ({ ...current, openNow: false }));
            }}><Text style={ui.buttonText}>Include places that are closed now</Text></Pressable>}
            <Pressable accessibilityRole="button" style={ui.button} onPress={edit}><Text style={ui.buttonText}>Change category or starting points</Text></Pressable>
          </View>}
          {state.data.Spots.map((spot, index) => {
            if (view === 'map' && index !== Math.min(selected, state.data.Spots.length - 1)) return null;
            const details = placeDetails(spot.properties);
            return <View key={`${spot.lat}:${spot.lon}:${index}`} style={ui.card}>
            <Text style={ui.eyebrow}>OPTION {index + 1}</Text>
            <Text style={[ui.label, { fontSize: 22 }]}>{spot.name?.trim() || `Unnamed ${category ? categoryPlaceNames[category] : 'place'}`}</Text>
            <Text style={[ui.body, { textTransform: 'capitalize' }]}>{details.category}</Text>
            {spot.open_now !== undefined && <Text style={[ui.label, { color: spot.open_now ? colors.green : colors.muted }]}>{openStatus(spot.open_now)}</Text>}
            <PlaceDetails properties={spot.properties} />
            <Text style={ui.label}>Rough walking estimates</Text>
            <View style={{ flexDirection: 'row', gap: 24, flexWrap: 'wrap' }}>
              <View><Text style={ui.label}>{walkingEstimate(spot.walk_min_1)}</Text><Text style={ui.body}>{(spot.dist_1 / 1000).toFixed(1)} km straight-line</Text><Text style={ui.body}>From your starting point</Text></View>
              <View><Text style={ui.label}>{walkingEstimate(spot.walk_min_2)}</Text><Text style={ui.body}>{(spot.dist_2 / 1000).toFixed(1)} km straight-line</Text><Text style={ui.body}>From their starting point</Text></View>
            </View>
            <View style={{ backgroundColor: '#E5EBDD', borderRadius: 12, padding: 12, gap: 4 }}>
              <Text style={ui.label}>Distance difference · {spot.gap.toLocaleString()} m</Text>
              <Text style={ui.body}>
                {spot.gap === 0
                  ? 'Equal distance from both starting points, rounded to meters.'
                  : `Farther from ${spot.dist_1 > spot.dist_2 ? 'your' : 'their'} starting point.`}
              </Text>
            </View>
            <SavePlaceButton place={spot} />
            <SharePlaceButton spot={spot} />
            {person1 && <DirectionsButton origin={person1} destination={spot} person="your" />}
            {person2 && <DirectionsButton origin={person2} destination={spot} person="their" />}
          </View>; })}
        </>}
      </View>
      <Pressable accessibilityRole="button" style={ui.button} onPress={edit}><Text style={ui.buttonText}>Edit starting locations</Text></Pressable>
    </ScrollView>
  </SafeAreaView>;
}
