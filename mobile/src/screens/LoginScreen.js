// Driver sign-in. Non-drivers are refused (useAuth.login throws DRIVER_ONLY_MESSAGE) with a link to sign up on the web.
import React, { useRef, useState } from 'react';
import {
  KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuth } from '../hooks/useAuth';
import { Banner, Button, colors } from '../components/ui';
import { errorText, openWeb } from '../utils/format';
import { API_ORIGIN } from '../config';

export default function LoginScreen() {
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [notDriver, setNotDriver] = useState(false);
  const passwordRef = useRef(null);

  const handleLogin = async () => {
    if (!email.trim() || !password) {
      setError('Enter your email and password.');
      return;
    }
    setLoading(true);
    setError(null);
    setNotDriver(false);
    try {
      await login(email.trim().toLowerCase(), password);
    } catch (e) {
      if (e?.code === 'NOT_DRIVER') {
        setNotDriver(true);
        setError(e.message);
      } else if (e?.response?.status === 401) {
        setError('Incorrect email or password.');
      } else {
        setError(errorText(e, 'Could not sign in. Please try again.'));
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.flex}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <View style={styles.logoContainer}>
            <View style={styles.logo}>
              <Text style={styles.logoText}>S</Text>
            </View>
            <Text style={styles.title}>strapQ Driver</Text>
            <Text style={styles.subtitle}>Sign in to receive and deliver jobs</Text>
          </View>

          <View style={styles.inputContainer}>
            <Text style={styles.label}>Email</Text>
            <TextInput
              style={styles.input}
              placeholder="you@example.com"
              placeholderTextColor={colors.faint}
              value={email}
              onChangeText={setEmail}
              keyboardType="email-address"
              autoCapitalize="none"
              autoCorrect={false}
              autoComplete="email"
              textContentType="username"
              returnKeyType="next"
              onSubmitEditing={() => passwordRef.current?.focus()}
              testID="login-email"
            />
          </View>

          <View style={styles.inputContainer}>
            <Text style={styles.label}>Password</Text>
            <TextInput
              ref={passwordRef}
              style={styles.input}
              placeholder="Your password"
              placeholderTextColor={colors.faint}
              value={password}
              onChangeText={setPassword}
              secureTextEntry
              autoComplete="password"
              textContentType="password"
              returnKeyType="go"
              onSubmitEditing={handleLogin}
              testID="login-password"
            />
          </View>

          {error ? <Banner type={notDriver ? 'warning' : 'error'} style={styles.banner}>{error}</Banner> : null}

          <Button title="Sign In" variant="success" onPress={handleLogin} loading={loading} testID="login-submit" />

          {notDriver ? (
            <Button
              title="Become a driver on the web"
              variant="outline"
              icon="open-outline"
              onPress={() => openWeb('onboarding')}
              style={styles.secondary}
            />
          ) : null}

          <TouchableOpacity style={styles.footer} onPress={() => openWeb('/register')}>
            <Text style={styles.footerText}>
              New to strapQ? <Text style={styles.footerLink}>Sign up as a driver on the web</Text>
            </Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.forgot} onPress={() => openWeb('/forgot-password')}>
            <Text style={styles.forgotText}>Forgot password?</Text>
          </TouchableOpacity>

          {__DEV__ ? <Text style={styles.devText}>API: {API_ORIGIN || 'not configured'}</Text> : null}
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.navy },
  flex: { flex: 1 },
  content: { flexGrow: 1, paddingHorizontal: 24, justifyContent: 'center', paddingVertical: 32 },
  logoContainer: { alignItems: 'center', marginBottom: 40 },
  logo: {
    width: 80,
    height: 80,
    backgroundColor: colors.emerald,
    borderRadius: 18,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 16,
  },
  logoText: { color: '#ffffff', fontSize: 36, fontWeight: '800' },
  title: { fontSize: 28, fontWeight: '800', color: '#ffffff', marginBottom: 6 },
  subtitle: { fontSize: 15, color: colors.faint },
  inputContainer: { marginBottom: 18 },
  label: { fontSize: 14, fontWeight: '600', color: '#e2e8f0', marginBottom: 8 },
  input: {
    backgroundColor: colors.navySoft,
    borderRadius: 12,
    paddingHorizontal: 16,
    paddingVertical: 14,
    fontSize: 16,
    color: '#ffffff',
    borderWidth: 1,
    borderColor: '#334155',
  },
  banner: { marginBottom: 16 },
  secondary: { marginTop: 10 },
  footer: { alignItems: 'center', marginTop: 28 },
  footerText: { color: colors.faint, fontSize: 14, textAlign: 'center' },
  footerLink: { color: '#34d399', fontWeight: '600' },
  forgot: { alignItems: 'center', marginTop: 14 },
  forgotText: { color: colors.muted, fontSize: 13 },
  devText: { color: '#475569', fontSize: 11, textAlign: 'center', marginTop: 24 },
});
