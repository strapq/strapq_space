/** Normalise FastAPI error payloads (string | {message} | pydantic 422 list) into one message. */
export function apiError(error, fallback = 'Something went wrong') {
    const detail = error?.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map((d) => d?.msg).filter(Boolean).join('; ') || fallback;
    if (detail && typeof detail === 'object') return detail.message || fallback;
    return fallback;
}
