// Where to land after login/register: an internal `?next=` path, else the dashboard.
// Only same-origin paths are honoured (no "//evil.com" or absolute URLs).
export function afterLoginPath(search = window.location.search) {
    const next = new URLSearchParams(search).get('next');
    return next && next.startsWith('/') && !next.startsWith('//') ? next : '/dashboard';
}

export const loginTo = (path) => `/login?next=${encodeURIComponent(path)}`;
