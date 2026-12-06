/** Normalise FastAPI error payloads (string | {message} | pydantic 422 list) into one message. */
export function apiError(error, fallback = 'Something went wrong') {
    if (!error?.response) {
        return `${fallback}: cannot reach the server. Please check your connection or try again in a moment.`;
    }
    const detail = error.response.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map((d) => d?.msg).filter(Boolean).join('; ') || fallback;
    if (detail && typeof detail === 'object') return detail.message || fallback;
    if (error.response.status >= 500) {
        return `${fallback} (server error ${error.response.status}). Please try again shortly.`;
    }
    return fallback;
}
