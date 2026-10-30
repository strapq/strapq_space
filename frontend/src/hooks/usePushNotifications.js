import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Get auth token from localStorage
const getAuthToken = () => {
    const stored = localStorage.getItem('strapq_auth');
    if (stored) {
        try {
            const { token } = JSON.parse(stored);
            return token;
        } catch {
            return null;
        }
    }
    return null;
};

// Create axios instance with auth
const createAuthRequest = () => {
    const token = getAuthToken();
    return axios.create({
        baseURL: API,
        headers: token ? { Authorization: `Bearer ${token}` } : {}
    });
};

// Convert VAPID key to Uint8Array
function urlBase64ToUint8Array(base64String) {
    const padding = '='.repeat((4 - base64String.length % 4) % 4);
    const base64 = (base64String + padding)
        .replace(/-/g, '+')
        .replace(/_/g, '/');

    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);

    for (let i = 0; i < rawData.length; ++i) {
        outputArray[i] = rawData.charCodeAt(i);
    }
    return outputArray;
}

export const usePushNotifications = () => {
    const [isSupported, setIsSupported] = useState(false);
    const [isSubscribed, setIsSubscribed] = useState(false);
    const [subscription, setSubscription] = useState(null);
    const [permission, setPermission] = useState('default');
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    // Check if push notifications are supported
    useEffect(() => {
        const supported = 'serviceWorker' in navigator && 'PushManager' in window;
        setIsSupported(supported);
        
        if (supported) {
            setPermission(Notification.permission);
            checkExistingSubscription();
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    // Check for existing subscription
    const checkExistingSubscription = useCallback(async () => {
        try {
            const registration = await navigator.serviceWorker.ready;
            const existingSubscription = await registration.pushManager.getSubscription();
            
            if (existingSubscription) {
                setSubscription(existingSubscription);
                setIsSubscribed(true);
            }
        } catch (err) {
            console.error('Error checking subscription:', err);
        }
    }, []);

    // Register service worker
    const registerServiceWorker = useCallback(async () => {
        try {
            const registration = await navigator.serviceWorker.register('/sw.js');
            console.log('Service Worker registered:', registration);
            return registration;
        } catch (err) {
            console.error('Service Worker registration failed:', err);
            throw err;
        }
    }, []);

    // Subscribe to push notifications
    const subscribe = useCallback(async () => {
        if (!isSupported) {
            setError('Push notifications are not supported');
            return false;
        }

        setLoading(true);
        setError(null);

        try {
            // Request permission
            const permissionResult = await Notification.requestPermission();
            setPermission(permissionResult);

            if (permissionResult !== 'granted') {
                setError('Permission denied for notifications');
                setLoading(false);
                return false;
            }

            // Get VAPID public key from server
            const configResponse = await axios.get(`${API}/push/config`);
            const vapidPublicKey = configResponse.data.vapid_public_key;

            if (!vapidPublicKey) {
                setError('Push notifications not configured on server');
                setLoading(false);
                return false;
            }

            // Register service worker if not already registered
            await registerServiceWorker();
            const registration = await navigator.serviceWorker.ready;

            // Subscribe to push
            const pushSubscription = await registration.pushManager.subscribe({
                userVisibleOnly: true,
                applicationServerKey: urlBase64ToUint8Array(vapidPublicKey)
            });

            // Send subscription to server with auth
            const authRequest = createAuthRequest();
            await authRequest.post('/push/subscribe', {
                subscription: pushSubscription.toJSON()
            });

            setSubscription(pushSubscription);
            setIsSubscribed(true);
            setLoading(false);
            return true;
        } catch (err) {
            console.error('Subscription error:', err);
            setError(err.message || 'Failed to subscribe');
            setLoading(false);
            return false;
        }
    }, [isSupported, registerServiceWorker]);

    // Unsubscribe from push notifications
    const unsubscribe = useCallback(async () => {
        if (!subscription) return false;

        setLoading(true);
        try {
            await subscription.unsubscribe();
            
            // Notify server with auth
            const authRequest = createAuthRequest();
            await authRequest.post('/push/unsubscribe', {
                endpoint: subscription.endpoint
            });

            setSubscription(null);
            setIsSubscribed(false);
            setLoading(false);
            return true;
        } catch (err) {
            console.error('Unsubscribe error:', err);
            setError(err.message);
            setLoading(false);
            return false;
        }
    }, [subscription]);

    return {
        isSupported,
        isSubscribed,
        permission,
        loading,
        error,
        subscribe,
        unsubscribe
    };
};

export default usePushNotifications;
