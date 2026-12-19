/**
 * Shrink a photo in the browser before upload: max 1600 px on the long side, JPEG ~82 %.
 * - Phone camera shots (often 4–12 MB) fit the 5 MB limit and upload fast on mobile data.
 * - iPhone HEIC photos are decoded by Safari and re-encoded as JPEG (the server doesn't take HEIC).
 * Falls back to the original file if the browser can't decode it (and it is already small/JPEG/PNG).
 */
const MAX_SIDE = 1600;
const QUALITY = 0.82;

function loadImage(file) {
    return new Promise((resolve, reject) => {
        const url = URL.createObjectURL(file);
        const img = new Image();
        img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
        img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('decode failed')); };
        img.src = url;
    });
}

export async function compressImage(file, { maxSide = MAX_SIDE, quality = QUALITY } = {}) {
    if (!file || !file.type?.startsWith('image/') || file.type === 'image/gif') return file;
    const small = file.size < 400 * 1024 && ['image/jpeg', 'image/png', 'image/webp'].includes(file.type);
    if (small) return file;
    try {
        let source;
        let w;
        let h;
        if (typeof createImageBitmap === 'function') {
            try {
                source = await createImageBitmap(file, { imageOrientation: 'from-image' });
            } catch {
                source = null;
            }
        }
        if (!source) source = await loadImage(file);
        w = source.width;
        h = source.height;
        const scale = Math.min(1, maxSide / Math.max(w, h));
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(w * scale);
        canvas.height = Math.round(h * scale);
        canvas.getContext('2d').drawImage(source, 0, 0, canvas.width, canvas.height);
        if (source.close) source.close();
        const blob = await new Promise((res) => canvas.toBlob(res, 'image/jpeg', quality));
        if (!blob) return file;
        const name = (file.name || 'photo').replace(/\.[^.]+$/, '') + '.jpg';
        return new File([blob], name, { type: 'image/jpeg', lastModified: Date.now() });
    } catch {
        return file;    // let the server validate the original
    }
}

export default compressImage;
