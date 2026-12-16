import AuthProvider from '../state/AuthProvider';
import { SavedPlacesProvider } from '../state/SavedPlacesProvider';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { SearchProvider } from '../state/SearchProvider';
import { colors } from '../components/ui';

export default function Layout() {
  return <AuthProvider><SearchProvider><SavedPlacesProvider>
    <StatusBar style="dark" />
    <Stack screenOptions={{ headerStyle: { backgroundColor: colors.background }, headerTintColor: colors.green, contentStyle: { backgroundColor: colors.background } }}>
      <Stack.Screen name="index" options={{ title: 'Meet Me' }} />
      <Stack.Screen name="saved" options={{ title: 'Saved places' }} />
      <Stack.Screen name="results" options={{ title: 'Your meeting spots', headerBackTitle: 'Edit' }} />
    </Stack>
  </SavedPlacesProvider></SearchProvider></AuthProvider>;
}
