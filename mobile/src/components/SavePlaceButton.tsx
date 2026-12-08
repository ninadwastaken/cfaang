import { Pressable, Text, View } from 'react-native';
import { useSavedPlaces } from '../state/SavedPlacesProvider';
import { placeKey, SavedPlace } from '../utils/savedPlaces';
import { ui } from './ui';
export default function SavePlaceButton({ place }: { place: SavedPlace }) {
  const { places, ready, error, toggle, retry } = useSavedPlaces();
  const saved = places.some(item => placeKey(item) === placeKey(place));
  return <View style={{ gap: 8 }}>
    <Pressable accessibilityRole="button" accessibilityState={{ selected: saved, disabled: !ready }} disabled={!ready} style={[ui.button, !ready && { opacity: 0.6 }]} onPress={() => toggle(place)}>
      <Text style={ui.buttonText}>{!ready ? 'Loading saved places…' : saved ? 'Remove saved place' : 'Save this place'}</Text>
    </Pressable>
    {!!error && <><Text accessibilityRole="alert" style={ui.error}>{error}</Text><Pressable accessibilityRole="button" style={ui.button} onPress={retry}><Text style={ui.buttonText}>Retry saved places</Text></Pressable></>}
  </View>;
}
