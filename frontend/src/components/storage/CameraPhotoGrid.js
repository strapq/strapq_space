import { useState } from 'react';
import { X, CheckCircle2 } from 'lucide-react';
import { toast } from 'sonner';
import { useUpload } from '@/hooks/useUpload';
import { CameraCapture } from '@/components/CameraCapture';

/**
 * Camera-only photo set (storage outside / inside photos). Each shot is taken with the live
 * camera and uploaded with capture='camera' — the API rejects gallery uploads for these fields.
 */
export function CameraPhotoGrid({ photos, onChange, min = 5, max = 12, label }) {
    const { upload } = useUpload();
    const [busy, setBusy] = useState(false);

    const add = async (file) => {
        if (photos.length >= max) { toast.error(`Up to ${max} photos`); return; }
        setBusy(true);
        try {
            const res = await upload(file, 'image', 'photos', 'camera');
            onChange([...photos, res.url]);
        } catch (e) {
            toast.error(e.message || 'Upload failed');
        } finally {
            setBusy(false);
        }
    };

    const done = photos.length >= min;
    return (
        <div className="space-y-2" data-testid={`camera-grid-${label}`}>
            <p className={`text-xs flex items-center gap-1 ${done ? 'text-emerald-700' : 'text-muted-foreground'}`}>
                {done && <CheckCircle2 className="w-3.5 h-3.5" />}
                {photos.length} / {min} minimum {label ? `(${label})` : ''} — camera only
            </p>
            <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
                {photos.map((p, i) => (
                    <div key={p} className="relative group aspect-square rounded-md overflow-hidden border">
                        <img src={p} alt={`${label} ${i + 1}`} className="w-full h-full object-cover" />
                        <button type="button" onClick={() => onChange(photos.filter((x) => x !== p))}
                            className="absolute top-1 right-1 w-6 h-6 rounded-full bg-black/60 text-white flex items-center justify-center opacity-80 hover:opacity-100"
                            aria-label="Remove photo">
                            <X className="w-3 h-3" />
                        </button>
                    </div>
                ))}
            </div>
            {photos.length < max && (
                <CameraCapture onCapture={add} busy={busy} guide="none" compact label={photos.length ? 'Take another' : 'Take photo'} />
            )}
        </div>
    );
}

export default CameraPhotoGrid;

