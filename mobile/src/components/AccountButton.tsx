import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { getSession, signOut } from '../../api';
import { ui } from './ui';
export default function AccountButton() {
  const [busy, setBusy] = useState(false);
  return <View style={{ gap: 8 }}><Text style={ui.body}>Signed in as {getSession()?.username}</Text>
    <Pressable accessibilityRole="button" disabled={busy} style={ui.button} onPress={async () => { setBusy(true); try { await signOut(); } catch { /* Local session is cleared even if the server is unreachable. */ } }}><Text style={ui.buttonText}>{busy ? 'Signing out…' : 'Sign out'}</Text></Pressable>
  </View>;
}
