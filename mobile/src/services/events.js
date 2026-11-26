// Minimal event emitter (React Native has no Node `events` module).
// Used to broadcast a global logout when any request comes back 401.
const listeners = new Map();

export const AUTH_EXPIRED = 'auth:expired';

export function on(event, fn) {
  if (!listeners.has(event)) listeners.set(event, new Set());
  listeners.get(event).add(fn);
  return () => listeners.get(event)?.delete(fn);
}

export function emit(event, payload) {
  (listeners.get(event) || []).forEach((fn) => {
    try {
      fn(payload);
    } catch (e) {
      console.warn(`strapQ: listener for ${event} failed`, e);
    }
  });
}

export default { on, emit, AUTH_EXPIRED };
