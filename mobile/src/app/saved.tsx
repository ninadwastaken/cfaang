import { useState } from 'react';
import { router } from 'expo-router';
import { ActivityIndicator, Linking, Pressable, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useSavedPlaces } from '../state/SavedPlacesProvider';
import { placeKey, SavedPlace } from '../utils/savedPlaces';
import { colors, ui } from '../components/ui';
import PlaceDetails from '../components/PlaceDetails';
import SavePlaceButton from '../components/SavePlaceButton';
import SharePlaceButton from '../components/SharePlaceButton';

function SavedCard({ place }: { place: SavedPlace }) {
  const [error, setError] = useState('');
  async function directions() {
    setError('');
    try {
      const query = new URLSearchParams({ api: '1', destination: `${place.lat},${place.lon}` });
      await Linking.openURL(`https://www.google.com/maps/dir/?${query}`);
    } catch { setError('Could not open maps. Please try again.'); }
  }
  return <View style={ui.card}>
    <Text style={[ui.label, { fontSize: 22 }]}>{place.name?.trim() || 'Unnamed place'}</Text>
    <PlaceDetails properties={place.properties} />
    <Pressable accessibilityRole="link" style={ui.button} onPress={directions}><Text style={ui.buttonText}>Directions in Google Maps ↗</Text></Pressable>
    {!!error && <Text accessibilityRole="alert" style={ui.error}>{error}</Text>}
    <SharePlaceButton spot={place} />
    <SavePlaceButton place={place} />
  </View>;
}
export default function SavedPlaces() {
  const { places, ready, error, retry } = useSavedPlaces();
  return <SafeAreaView edges={['bottom', 'left', 'right']} style={ui.screen}>
    <ScrollView contentContainerStyle={ui.content}>
      <Text style={ui.eyebrow}>YOUR COLLECTION</Text>
      <Text style={ui.title}>Meet here{'\n'}another time.</Text>
      <Text style={ui.body}>Saved on this device. Addresses and listed hours may have changed. Search again for walking estimates from your current starting points.</Text>
      {!!error && <View style={ui.card}><Text accessibilityRole="alert" style={ui.error}>{error}</Text><Pressable accessibilityRole="button" style={ui.button} onPress={retry}><Text style={ui.buttonText}>Retry saved places</Text></Pressable></View>}
      {!ready && !error && <ActivityIndicator color={colors.green} />}
      {ready && places.length === 0 && <View style={ui.card}><Text style={ui.label}>No saved places yet</Text><Text style={ui.body}>Find a meeting spot and tap Save this place to keep it here.</Text></View>}
      {ready && <Text accessibilityLiveRegion="polite" style={ui.label}>{places.length} saved {places.length === 1 ? 'place' : 'places'}</Text>}
      {places.map(place => <SavedCard key={placeKey(place)} place={place} />)}
      <Pressable accessibilityRole="button" style={ui.button} onPress={() => { if (router.canGoBack()) router.back(); else router.replace('/'); }}><Text style={ui.buttonText}>Back to meeting search</Text></Pressable>
    </ScrollView>
  </SafeAreaView>;
}
