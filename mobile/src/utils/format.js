// Shared formatting + error helpers.
import { Alert, Linking } from 'react-native';
import { webUrl } from '../config';

export const naira = (n) => `\u20A6${Math.round(Number(n) || 0).toLocaleString()}`;

/** Human message from an axios error (FastAPI detail may be a string, a list or an object). */
export const errorText = (error, fallback = 'Something went wrong') => {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((d) => d?.msg).filter(Boolean).join('; ') || fallback;
  if (detail?.message) return detail.message;
  if (!error?.response && error?.message) {
    return error.message === 'Network Error' ? 'No connection to strapQ. Check your internet and try again.' : error.message;
  }
  return fallback;
};

export const statusLabel = (status) =>
  ({ pending: 'Pending', matched: 'Assigned', in_transit: 'In Transit', delivered: 'Delivered', cancelled: 'Cancelled' }[
    status
  ] || String(status || '').replace(/_/g, ' '));

export const statusColors = {
  pending: { bg: '#fef3c7', text: '#92400e' },
  matched: { bg: '#dbeafe', text: '#1e40af' },
  in_transit: { bg: '#ede9fe', text: '#5b21b6' },
  delivered: { bg: '#d1fae5', text: '#065f46' },
  cancelled: { bg: '#fee2e2', text: '#991b1b' },
};

export const isOpenJob = (job) => job?.status === 'matched' || job?.status === 'in_transit';

export const timeAgo = (iso) => {
  if (!iso) return null;
  const secs = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (secs < 60) return 'just now';
  const mins = Math.round(secs / 60);
  if (mins < 60) return `${mins} min ago`;
  return `${Math.round(mins / 60)} h ago`;
};

/** Open a strapQ web page ("Complete on web") — onboarding, verification, wallet. */
export const openWeb = async (key) => {
  const url = webUrl(key);
  try {
    await Linking.openURL(url);
  } catch (e) {
    Alert.alert('Could not open the browser', `Visit ${url} to continue.`);
  }
};

/**
 * Accepting a job (directly or via an agreed negotiation) can fail with 402 when the wallet can't
 * cover strapQ's 2% commission. detail = {message, commission, dva_details?}. Offer a web top-up.
 */
export const alertJobError = (error, title = 'Could not accept job', fallback = 'Failed to accept job') => {
  if (error?.response?.status === 402) {
    const detail = error.response.data?.detail || {};
    const dva = detail.dva_details;
    const transfer =
      dva?.account_number ? `\n\nOr transfer to ${dva.bank || 'your wallet account'} ${dva.account_number}${dva.account_name ? ` (${dva.account_name})` : ''}.` : '';
    Alert.alert(
      'Top up your wallet',
      `${(typeof detail === 'string' ? detail : detail.message) || 'Insufficient wallet balance'}${transfer}`,
      [
        { text: 'Not now', style: 'cancel' },
        { text: 'Top up on web', onPress: () => openWeb('wallet') },
      ]
    );
    return;
  }
  Alert.alert(title, errorText(error, fallback));
};
