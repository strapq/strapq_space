import { useRef } from 'react';
import { ImagePlus, Loader2, X } from 'lucide-react';
import { toast } from 'sonner';
import { useUpload } from '@/hooks/useUpload';

const MAX_BYTES = 5 * 1024 * 1024;

/**
 * Optional product photo for an order item. Uploads to the public "photos" bucket
 * (POST /api/uploads/image) and hands back the public URL to store as item.image_url.
 * Never required — shows a small "Photo" button, then a thumbnail with a remove control.
 */
export function ItemPhotoInput({ value, onChange, testId }) {
    const { upload, uploading, progress } = useUpload();
    const inputRef = useRef(null);

    const onFile = async (e) => {
        const file = e.target.files?.[0];
        e.target.value = '';
        if (!file) return;
        if (!file.type?.startsWith('image/')) { toast.error('Choose an image file (JPG, PNG or WebP)'); return; }
        if (file.size > MAX_BYTES) { toast.error('Photo is too large — max 5 MB'); return; }
        try {
            const r = await upload(file, 'image', 'photos');
            onChange?.(r.url || r.preview_url || '');
        } catch (err) {
            toast.error(err.message || 'Photo upload failed');
        }
    };

    return (
        <div className="flex items-center" data-testid={testId}>
            <input ref={inputRef} type="file" accept="image/jpeg,image/png,image/webp,image/gif" className="hidden" onChange={onFile} />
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
            ) : (
                <button
                    type="button"
                    onClick={() => inputRef.current?.click()}
                    disabled={uploading}
                    className="h-9 px-2 inline-flex items-center gap-1 rounded-sm border border-dashed text-xs text-muted-foreground hover:border-primary/50 hover:text-foreground disabled:opacity-60"
                    title="Add a photo of this item (optional)"
                >
                    {uploading
                        ? <><Loader2 className="w-3.5 h-3.5 animate-spin" />{progress ? `${progress}%` : ''}</>
                        : <><ImagePlus className="w-3.5 h-3.5" />Photo</>}
                </button>
            )}
        </div>
    );
}

export default ItemPhotoInput;
