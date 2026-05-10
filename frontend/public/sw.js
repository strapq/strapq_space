/* eslint-disable no-restricted-globals */

// strapQ Service Worker for Push Notifications

const CACHE_NAME = 'strapq-v1';

// Install event
self.addEventListener('install', (event) => {
    console.log('Service Worker: Installing...');
    self.skipWaiting();
});

// Activate event
self.addEventListener('activate', (event) => {
    console.log('Service Worker: Activated');
    event.waitUntil(clients.claim());
});

// Push event - receive push notification
self.addEventListener('push', (event) => {
    console.log('Service Worker: Push received');
    
    let data = {
        title: 'strapQ',
        body: 'You have a new notification',
        icon: '/logo192.png',
        badge: '/logo192.png',
        tag: 'strapq-notification',
        data: {}
    };
    
    if (event.data) {
        try {
            data = { ...data, ...event.data.json() };
        } catch (e) {
            data.body = event.data.text();
        }
    }
    
    const options = {
        body: data.body,
        icon: data.icon || '/logo192.png',
        badge: data.badge || '/logo192.png',
        tag: data.tag || 'strapq-notification',
        vibrate: [200, 100, 200],
        data: data.data || {},
        actions: data.actions || [],
        requireInteraction: data.requireInteraction || false
    };
    
    event.waitUntil(
        self.registration.showNotification(data.title, options)
    );
});

// Notification click event
self.addEventListener('notificationclick', (event) => {
    console.log('Service Worker: Notification clicked');
    event.notification.close();
    
    const urlToOpen = event.notification.data?.url || '/';
    
    event.waitUntil(
        clients.matchAll({ type: 'window', includeUncontrolled: true })
            .then((clientList) => {
                // Check if there's already a window open
                for (const client of clientList) {
                    if (client.url.includes(self.location.origin) && 'focus' in client) {
                        client.focus();
                        if (urlToOpen !== '/') {
                            client.navigate(urlToOpen);
                        }
                        return;
                    }
                }
                // Open new window if none exists
                if (clients.openWindow) {
                    return clients.openWindow(urlToOpen);
                }
            })
    );
});

// Background sync for location updates
self.addEventListener('sync', (event) => {
    console.log('Service Worker: Sync event', event.tag);
    
    if (event.tag === 'location-sync') {
        event.waitUntil(syncLocationData());
    }
});

async function syncLocationData() {
    // Get pending location updates from IndexedDB
    try {
        const db = await openDB();
        const pendingUpdates = await getAllPendingUpdates(db);
        
        for (const update of pendingUpdates) {
            try {
                const response = await fetch(update.url, {
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json',
                        'Authorization': update.token
                    },
                    body: JSON.stringify(update.data)
                });
                
                if (response.ok) {
                    await deletePendingUpdate(db, update.id);
                }
            } catch (error) {
                console.error('Failed to sync location:', error);
            }
        }
    } catch (error) {
        console.error('Sync failed:', error);
    }
}

function openDB() {
    return new Promise((resolve, reject) => {
        const request = indexedDB.open('strapq-offline', 1);
        
        request.onerror = () => reject(request.error);
        request.onsuccess = () => resolve(request.result);
        
        request.onupgradeneeded = (event) => {
            const db = event.target.result;
            if (!db.objectStoreNames.contains('pending-locations')) {
                db.createObjectStore('pending-locations', { keyPath: 'id', autoIncrement: true });
            }
        };
    });
}

function getAllPendingUpdates(db) {
    return new Promise((resolve, reject) => {
        const transaction = db.transaction(['pending-locations'], 'readonly');
        const store = transaction.objectStore('pending-locations');
        const request = store.getAll();
        
        request.onerror = () => reject(request.error);
        request.onsuccess = () => resolve(request.result);
    });
}

function deletePendingUpdate(db, id) {
    return new Promise((resolve, reject) => {
        const transaction = db.transaction(['pending-locations'], 'readwrite');
        const store = transaction.objectStore('pending-locations');
        const request = store.delete(id);
        
        request.onerror = () => reject(request.error);
        request.onsuccess = () => resolve();
    });
}
