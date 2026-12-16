import { useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { registerAccount, signIn } from '../../api';
import ApiStatus from './ApiStatus';
import { colors, ui } from './ui';

export default function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [register, setRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  async function submit() {
    if (busy) return;
    setError(''); setNotice('');
    if (username.trim().length < 3 || username.trim().length > 32 || !password || (register && (password.length < 12 || password.length > 128))) {
      setError(register ? 'Use a username of 3–32 characters and a password of 12–128 characters.' : 'Enter your username and password.'); return;
    }
    setBusy(true);
    try {
      if (register) {
        await registerAccount(username, password);
        setRegister(false); setPassword(''); setNotice('Account created. Sign in with your new password.');
      } else { await signIn(username, password); setPassword(''); }
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'Could not sign in. Try again.'); }
    finally { setBusy(false); }
  }
  return <SafeAreaView style={ui.screen}><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={ui.content}>
    <Text style={ui.eyebrow}>MEET ME · NYC</Text>
    <Text style={ui.title}>{register ? 'Make an account.' : 'Welcome back.'}</Text>
    <Text style={ui.body}>Sign in to find meeting places. Your password and sign-in token are kept only for this session. Saved places stay on this device.</Text>
    <View style={ui.card}>
      <Text style={ui.label}>Username</Text>
      <TextInput accessibilityLabel="Username" autoCapitalize="none" autoCorrect={false} autoComplete="username" value={username} onChangeText={setUsername} editable={!busy} style={ui.input} />
      <Text style={ui.label}>Password</Text>
      <TextInput accessibilityLabel="Password" secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete={register ? 'new-password' : 'current-password'} value={password} onChangeText={setPassword} editable={!busy} onSubmitEditing={submit} style={ui.input} />
      {!!error && <Text accessibilityRole="alert" style={ui.error}>{error}</Text>}
      {!!notice && <Text accessibilityLiveRegion="polite" style={ui.body}>{notice}</Text>}
      {busy && <ActivityIndicator color={colors.green} />}
      <Pressable accessibilityRole="button" disabled={busy} accessibilityState={{ disabled: busy }} style={ui.button} onPress={submit}><Text style={ui.buttonText}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</Text></Pressable>
      <Pressable accessibilityRole="button" disabled={busy} style={ui.button} onPress={() => { setRegister(value => !value); setPassword(''); setError(''); setNotice(''); }}><Text style={ui.buttonText}>{register ? 'Already have an account? Sign in' : 'New here? Create an account'}</Text></Pressable>
    </View>
    <ApiStatus />
  </ScrollView></SafeAreaView>;
}
