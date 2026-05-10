import { useState, useEffect, useRef, useCallback } from 'react';
import * as Location from 'expo-location';
import * as TaskManager from 'expo-task-manager';
import api from '../services/api';

const LOCATION_TASK_NAME = 'strapq-background-location';

// Define the background task
TaskManager.defineTask(LOCATION_TASK_NAME, async ({ data, error }) => {
  if (error) {
    console.error('Background location error:', error);
    return;
  }
  
  if (data) {
    const { locations } = data;
    const location = locations[0];
    
    if (location) {
      try {
        // Get stored order ID and token
        const AsyncStorage = require('@react-native-async-storage/async-storage').default;
        const orderId = await AsyncStorage.getItem('activeOrderId');
        const token = await AsyncStorage.getItem('strapq_token');
        
        if (orderId && token) {
          await api.updateOrderLocation(orderId, {
            lat: location.coords.latitude,
            lng: location.coords.longitude,
            speed: location.coords.speed ? location.coords.speed * 3.6 : null, // m/s to km/h
            heading: location.coords.heading,
          });
          console.log('Background location sent:', location.coords);
        }
      } catch (error) {
        console.error('Failed to send background location:', error);
      }
    }
  }
});

export const useBackgroundLocation = () => {
  const [isTracking, setIsTracking] = useState(false);
  const [currentLocation, setCurrentLocation] = useState(null);
  const [error, setError] = useState(null);
  const [permissionStatus, setPermissionStatus] = useState(null);
  const foregroundSubscription = useRef(null);

  // Check permissions on mount
  useEffect(() => {
    checkPermissions();
    return () => {
      stopTracking();
    };
  }, []);

  const checkPermissions = async () => {
    const { status: foreground } = await Location.getForegroundPermissionsAsync();
    const { status: background } = await Location.getBackgroundPermissionsAsync();
    
    setPermissionStatus({
      foreground,
      background,
    });
    
    return { foreground, background };
  };

  const requestPermissions = async () => {
    try {
      // Request foreground permission first
      const { status: foreground } = await Location.requestForegroundPermissionsAsync();
      
      if (foreground !== 'granted') {
        setError('Foreground location permission denied');
        return false;
      }
      
      // Then request background permission
      const { status: background } = await Location.requestBackgroundPermissionsAsync();
      
      if (background !== 'granted') {
        setError('Background location permission denied. You may need to enable it in settings.');
        // Still allow foreground tracking
      }
      
      setPermissionStatus({ foreground, background });
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  };

  const startTracking = useCallback(async (orderId) => {
    try {
      setError(null);
      
      // Store order ID for background task
      const AsyncStorage = require('@react-native-async-storage/async-storage').default;
      await AsyncStorage.setItem('activeOrderId', orderId);
      
      // Request permissions if needed
      const permissions = await checkPermissions();
      if (permissions.foreground !== 'granted') {
        const granted = await requestPermissions();
        if (!granted) return false;
      }
      
      // Start foreground location watching
      foregroundSubscription.current = await Location.watchPositionAsync(
        {
          accuracy: Location.Accuracy.High,
          timeInterval: 10000, // 10 seconds
          distanceInterval: 50, // 50 meters
        },
        (location) => {
          setCurrentLocation({
            lat: location.coords.latitude,
            lng: location.coords.longitude,
            speed: location.coords.speed ? location.coords.speed * 3.6 : null,
            heading: location.coords.heading,
            accuracy: location.coords.accuracy,
            timestamp: location.timestamp,
          });
        }
      );
      
      // Start background location tracking if permitted
      if (permissions.background === 'granted' || permissionStatus?.background === 'granted') {
        await Location.startLocationUpdatesAsync(LOCATION_TASK_NAME, {
          accuracy: Location.Accuracy.Balanced,
          timeInterval: 60000, // 1 minute
          distanceInterval: 100, // 100 meters
          deferredUpdatesInterval: 60000,
          deferredUpdatesDistance: 100,
          showsBackgroundLocationIndicator: true,
          foregroundService: {
            notificationTitle: 'strapQ Driver',
            notificationBody: 'Tracking your delivery location',
            notificationColor: '#0f172a',
          },
        });
        console.log('Background location tracking started');
      }
      
      setIsTracking(true);
      return true;
    } catch (err) {
      setError(err.message);
      console.error('Start tracking error:', err);
      return false;
    }
  }, [permissionStatus]);

  const stopTracking = useCallback(async () => {
    try {
      // Stop foreground subscription
      if (foregroundSubscription.current) {
        foregroundSubscription.current.remove();
        foregroundSubscription.current = null;
      }
      
      // Stop background tracking
      const isRunning = await TaskManager.isTaskRegisteredAsync(LOCATION_TASK_NAME);
      if (isRunning) {
        await Location.stopLocationUpdatesAsync(LOCATION_TASK_NAME);
        console.log('Background location tracking stopped');
      }
      
      // Clear stored order ID
      const AsyncStorage = require('@react-native-async-storage/async-storage').default;
      await AsyncStorage.removeItem('activeOrderId');
      
      setIsTracking(false);
      setCurrentLocation(null);
    } catch (err) {
      console.error('Stop tracking error:', err);
    }
  }, []);

  const sendLocationNow = useCallback(async (orderId) => {
    try {
      const location = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.High,
      });
      
      const locationData = {
        lat: location.coords.latitude,
        lng: location.coords.longitude,
        speed: location.coords.speed ? location.coords.speed * 3.6 : null,
        heading: location.coords.heading,
      };
      
      setCurrentLocation({
        ...locationData,
        accuracy: location.coords.accuracy,
        timestamp: location.timestamp,
      });
      
      const result = await api.updateOrderLocation(orderId, locationData);
      return result;
    } catch (err) {
      setError(err.message);
      throw err;
    }
  }, []);

  return {
    isTracking,
    currentLocation,
    error,
    permissionStatus,
    requestPermissions,
    startTracking,
    stopTracking,
    sendLocationNow,
  };
};

export default useBackgroundLocation;
