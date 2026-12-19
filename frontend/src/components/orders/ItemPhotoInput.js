import { useRef } from 'react';
import { Camera, ImagePlus, Loader2, X } from 'lucide-react';
import { toast } from 'sonner';
import { useUpload } from '@/hooks/useUpload';
import { compressImage } from '@/lib/imageCompress';

const MAX_BYTES = 5 * 1024 * 1024;

/**
 * Optional product photo for an order item: take it with the camera or pick from the gallery.
 * The photo is resized/converted to JPEG in the browser (phone shots are often > 5 MB or HEIC),
 * uploaded to the public "photos" bucket (POST /api/uploads/image) and the URL is stored as
 * item.image_url. Never required.
 */
export function ItemPhotoInput({ value, onChange, testId }) {
    const { upload, uploading, progress } = useUpload();
    const cameraRef = useRef(null);
    const galleryRef = useRef(null);

    const onFile = async (e) => {
        const picked = e.target.files?.[0];
        e.target.value = '';
        if (!picked) return;
        if (picked.type && !picked.type.startsWith('image/')) { toast.error('Choose a photo (JPG, PNG or WebP)'); return; }
        const file = await compressImage(picked);
        if (file.size > MAX_BYTES) { toast.error('Photo is too large — max 5 MB'); return; }
        try {
            const r = await upload(file, 'image', 'photos');
            onChange?.(r.url || r.preview_url || '');
        } catch (err) {
            toast.error(err.message || 'Photo upload failed');
        }
    };

    const btn = 'h-9 px-2 inline-flex items-center gap-1 rounded-sm border border-dashed text-xs text-muted-foreground hover:border-primary/50 hover:text-foreground disabled:opacity-60';

    return (
        <div className="flex items-center gap-1" data-testid={testId}>
            <input ref={cameraRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={onFile} />
            <input ref={galleryRef} type="file" accept="image/*" className="hidden" onChange={onFile} />
            {value ? (
                <div className="relative">
                    <a href={value} target="_blank" rel="noopener noreferrer">
                        <img src={value} alt="Item" className="w-9 h-9 rounded-sm object-cover border" />
                    </a>
                    <button
                        type="button"
                        onClick={() => onChange?.('')}
                        className="absolute -top-1.5 -right-1.5 w-4 h-4 rounded-full bg-foreground text-background flex items-center justify-center"
                        aria-label="Remove photo"
                        title="Remove photo"
                    >
                        <X className="w-3 h-3" />
                    </button>
                </div>
            ) : uploading ? (
                <span className={btn}><Loader2 className="w-3.5 h-3.5 animate-spin" />{progress ? `${progress}%` : 'Uploading'}</span>
            ) : (
                <>
                    <button type="button" onClick={() => cameraRef.current?.click()} className={btn} title="Take a photo (optional)" data-testid={testId ? `${testId}-camera` : undefined}>
                        <Camera className="w-3.5 h-3.5" />Camera
                    </button>
                    <button type="button" onClick={() => galleryRef.current?.click()} className={btn} title="Choose a photo (optional)" data-testid={testId ? `${testId}-gallery` : undefined}>
                        <ImagePlus className="w-3.5 h-3.5" />Gallery
                    </button>
                </>
            )}
        </div>
    );
}

export default ItemPhotoInput;
