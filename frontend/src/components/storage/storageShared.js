// Shared helpers for storage listings (Phase 1: list + request).
import { useRef, useState } from 'react';
import { ImagePlus, Loader2, Star, X } from 'lucide-react';
import { toast } from 'sonner';
import { useUpload } from '@/hooks/useUpload';

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export const TYPE_LABELS = {
    warehouse: 'Warehouse',
    cold_storage: 'Cold storage',
    fulfillment_centre: 'Fulfilment centre',
    dark_store: 'Mini store',
    mini_storage: 'Mini storage',
};

export const MODE_LABELS = { full: 'Whole space', shared_slot: 'Shared (by m²)' };
export const CATEGORY_LABELS = { agricultural: 'Agricultural goods', non_agricultural: 'Non-agricultural goods' };
export const PERISHABLE_LABELS = { perishable: 'Perishable', non_perishable: 'Non-perishable' };

export const naira = (v) => (v || v === 0)
    ? `₦${Number(v).toLocaleString('en-NG', { maximumFractionDigits: 0 })}`
    : '—';

export function priceLine(listing) {
    if (listing.rental_mode === 'shared_slot' && listing.price_per_slot) {
        return `${naira(listing.price_per_slot)} / m² / month`;
    }
    if (listing.price_per_month) return `${naira(listing.price_per_month)} / month`;
    return 'Price on request';
}

export const SUB_STATUS = {
    free: { label: 'Free — no customer yet', tone: 'bg-muted text-foreground' },
    trial: { label: 'Free month', tone: 'bg-blue-100 text-blue-800 border-blue-200' },
    active: { label: 'Subscription active', tone: 'bg-green-100 text-green-800 border-green-200' },
    due: { label: 'Subscription due', tone: 'bg-amber-100 text-amber-800 border-amber-200' },
};

export const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString('en-NG', { day: 'numeric', month: 'short', year: 'numeric' }) : '—');

export const waLink = (phone, text = '') => {
    let digits = String(phone || '').replace(/\D/g, '');
    if (digits.startsWith('0')) digits = `234${digits.slice(1)}`;
    return `https://wa.me/${digits}${text ? `?text=${encodeURIComponent(text)}` : ''}`;
};

/** Upload / reorder / remove listing photos. The first photo is the cover. */
export function PhotoUploader({ photos, onChange, min = 5, max = 20 }) {
    const { upload } = useUpload();
    const inputRef = useRef(null);
    const [busy, setBusy] = useState(0);

    const addFiles = async (files) => {
        const list = Array.from(files || []).slice(0, Math.max(0, max - photos.length));
        if (!list.length) return;
        setBusy(list.length);
        const added = [];
        for (const file of list) {
            try {
                const res = await upload(file, 'image', 'assets');
                added.push(res.url || res.preview_url);
            } catch (e) {
                toast.error(`${file.name}: ${e.message || 'upload failed'}`);
            } finally {
                setBusy((n) => n - 1);
            }
        }
        if (added.length) onChange([...photos, ...added]);
    };

    const remove = (i) => onChange(photos.filter((_, idx) => idx !== i));
    const makeCover = (i) => onChange([photos[i], ...photos.filter((_, idx) => idx !== i)]);

    return (
        <div className="space-y-2">
            <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
                {photos.map((url, i) => (
                    <div key={url + i} className="relative aspect-square rounded-sm overflow-hidden border group">
                        <img src={url} alt="" className="w-full h-full object-cover" />
                        {i === 0 && (
                            <span className="absolute bottom-1 left-1 text-[10px] bg-black/70 text-white px-1.5 rounded-sm">Cover</span>
                        )}
                        <div className="absolute top-1 right-1 flex gap-1 opacity-90">
                            {i !== 0 && (
                                <button type="button" title="Make cover" onClick={() => makeCover(i)}
                                    className="w-6 h-6 rounded-sm bg-black/60 text-white flex items-center justify-center">
                                    <Star className="w-3 h-3" />
                                </button>
                            )}
                            <button type="button" title="Remove" onClick={() => remove(i)}
                                className="w-6 h-6 rounded-sm bg-black/60 text-white flex items-center justify-center">
                                <X className="w-3 h-3" />
                            </button>
                        </div>
                    </div>
                ))}
                {photos.length < max && (
                    <button type="button" onClick={() => inputRef.current?.click()} disabled={busy > 0}
                        className="aspect-square rounded-sm border-2 border-dashed flex flex-col items-center justify-center text-muted-foreground hover:border-primary/50 hover:text-foreground transition-colors"
                        data-testid="add-storage-photos">
                        {busy > 0 ? <Loader2 className="w-5 h-5 animate-spin" /> : <ImagePlus className="w-5 h-5" />}
                        <span className="text-xs mt-1">{busy > 0 ? `Uploading ${busy}…` : 'Add photos'}</span>
                    </button>
                )}
            </div>
            <input ref={inputRef} type="file" accept="image/jpeg,image/png,image/webp" multiple className="hidden"
                onChange={(e) => { addFiles(e.target.files); e.target.value = ''; }} />
            <p className={`text-xs ${photos.length >= min ? 'text-green-700' : 'text-muted-foreground'}`}>
                {photos.length} / {min} photos minimum — show the outside, entrance, inside, floor and any special equipment.
            </p>
        </div>
    );
}

/** Simple photo carousel for listing details. */
export function PhotoGallery({ photos = [] }) {
    const [i, setI] = useState(0);
    if (!photos.length) return <div className="aspect-video bg-muted rounded-sm" />;
    return (
        <div className="space-y-2">
            <div className="aspect-video rounded-sm overflow-hidden bg-muted">
                <img src={photos[i]} alt="" className="w-full h-full object-cover" />
            </div>
            <div className="flex gap-2 overflow-x-auto pb-1">
                {photos.map((p, idx) => (
                    <button key={p + idx} type="button" onClick={() => setI(idx)}
                        className={`w-16 h-12 shrink-0 rounded-sm overflow-hidden border-2 ${idx === i ? 'border-primary' : 'border-transparent'}`}>
                        <img src={p} alt="" className="w-full h-full object-cover" />
                    </button>
                ))}
            </div>
        </div>
    );
}

