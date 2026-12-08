import { router } from 'expo-router';
import { Pressable, Text } from 'react-native';
import { ui } from './ui';
export default function SavedPlacesLink() {
  return <Pressable accessibilityRole="button" style={ui.button} onPress={() => router.push('/saved')}><Text style={ui.buttonText}>Saved places</Text></Pressable>;
}
