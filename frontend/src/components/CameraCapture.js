import { useEffect, useRef, useState } from 'react';
import { Camera, RefreshCw, X, Loader2, CheckCircle2, SwitchCamera } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';

/**
 * Live camera capture — NO file picker / gallery. Used wherever strapQ requires a photo taken
 * on the spot (KYC documents, selfies, storage photos). The captured frame is returned as a JPEG
 * File; callers upload it with `capture: 'camera'` so the server can enforce camera-only fields.
 *
 * Props:
 *   onCapture(file)   called with the captured JPEG File (await it to show the uploading state)
 *   facing            'environment' (back camera, documents) | 'user' (front camera, selfies)
 *   guide             'card' | 'face' | 'none' — on-screen framing guide
 *   previewUrl        image to show once captured (e.g. upload preview_url)
 *   busy              show an uploading spinner on the preview
 *   label             button label
 *   compact           smaller idle state (for photo grids)
 */
export function CameraCapture({
    onCapture, facing = 'environment', guide = 'card', previewUrl, busy = false,
    label = 'Open camera', compact = false, disabled = false,
}) {
    const videoRef = useRef(null);
    const canvasRef = useRef(null);
    const streamRef = useRef(null);
    const [streaming, setStreaming] = useState(false);
    const [mode, setMode] = useState(facing);

    const stop = () => {
        streamRef.current?.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
        setStreaming(false);
    };

    const start = async (wanted = mode) => {
        if (!navigator.mediaDevices?.getUserMedia) {
            toast.error('Your browser cannot open the camera. Use Chrome or Safari on your phone.');
            return;
        }
        stop();
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: { facingMode: { ideal: wanted }, width: { ideal: 1600 }, height: { ideal: 1200 } },
                audio: false,
            });
            streamRef.current = stream;
            setMode(wanted);
            setStreaming(true);
            // the <video> is rendered once streaming=true
            requestAnimationFrame(() => {
                if (videoRef.current) {
                    videoRef.current.srcObject = stream;
                    videoRef.current.play?.().catch(() => {});
                }
            });
        } catch (err) {
            toast.error('Camera access was blocked. Allow camera permission for strapQ and try again.');
        }
    };

    const snap = () => {
        const video = videoRef.current;
        const canvas = canvasRef.current;
        if (!video || !canvas || !video.videoWidth) return;
        // Downscale large frames (max 1600px) to keep uploads small on mobile data
        const scale = Math.min(1, 1600 / Math.max(video.videoWidth, video.videoHeight));
        canvas.width = Math.round(video.videoWidth * scale);
        canvas.height = Math.round(video.videoHeight * scale);
        const ctx = canvas.getContext('2d');
        if (mode === 'user') {            // un-mirror selfies
            ctx.translate(canvas.width, 0);
            ctx.scale(-1, 1);
        }
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(async (blob) => {
            if (!blob) return;
            stop();
            await onCapture(new File([blob], `capture-${Date.now()}.jpg`, { type: 'image/jpeg' }));
        }, 'image/jpeg', 0.85);
    };

    useEffect(() => () => stop(), []); // eslint-disable-line react-hooks/exhaustive-deps

    if (streaming) {
        return (
            <div className="relative rounded-lg overflow-hidden bg-black">
                <video
                    ref={videoRef}
                    autoPlay
                    playsInline
                    muted
                    className="w-full max-h-[60vh] object-contain"
                    style={mode === 'user' ? { transform: 'scaleX(-1)' } : undefined}
                />
                {guide !== 'none' && (
                    <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
                        {guide === 'face'
                            ? <div className="w-44 h-56 border-2 border-white/60 rounded-[50%]" />
                            : <div className="w-[85%] aspect-[1.6] border-2 border-white/70 rounded-lg" />}
                    </div>
                )}
                <div className="absolute bottom-3 left-0 right-0 flex items-center justify-center gap-3">
                    <Button type="button" size="icon" variant="secondary" onClick={() => start(mode === 'user' ? 'environment' : 'user')} aria-label="Switch camera">
                        <SwitchCamera className="w-4 h-4" />
                    </Button>
                    <button type="button" onClick={snap} aria-label="Take photo" data-testid="camera-shutter"
                        className="w-16 h-16 rounded-full bg-white border-4 border-primary shadow-lg active:scale-95 transition" />
                    <Button type="button" size="icon" variant="destructive" onClick={stop} aria-label="Close camera">
                        <X className="w-4 h-4" />
                    </Button>
                </div>
                <canvas ref={canvasRef} className="hidden" />
            </div>
        );
    }

    if (previewUrl) {
        return (
            <div className="relative group rounded-lg overflow-hidden border bg-muted/30">
                <img src={previewUrl} alt="Captured" className={`w-full object-cover ${compact ? 'h-24' : 'max-h-56'}`} />
                <div className="absolute inset-x-0 bottom-0 flex items-center justify-between gap-2 p-1.5 bg-black/50 text-white text-xs">
                    <span className="flex items-center gap-1">
                        {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5 text-emerald-300" />}
                        {busy ? 'Uploading…' : 'Captured'}
                    </span>
                    <button type="button" onClick={() => start()} disabled={busy || disabled} className="flex items-center gap-1 hover:underline">
                        <RefreshCw className="w-3 h-3" /> Retake
                    </button>
                </div>
                <canvas ref={canvasRef} className="hidden" />
            </div>
        );
    }

    return (
        <div className={`border-2 border-dashed border-border rounded-lg text-center ${compact ? 'p-3' : 'p-6'}`}>
            {busy ? (
                <Loader2 className="w-6 h-6 animate-spin text-primary mx-auto" />
            ) : (
                <>
                    {!compact && <Camera className="w-8 h-8 text-muted-foreground mx-auto mb-2" />}
                    <Button type="button" variant="outline" size={compact ? 'sm' : 'default'} onClick={() => start()} disabled={disabled} data-testid="camera-open">
                        <Camera className="w-4 h-4 mr-2" /> {label}
                    </Button>
                    {!compact && <p className="text-[11px] text-muted-foreground mt-2">Camera only — gallery uploads aren't accepted</p>}
                </>
            )}
            <canvas ref={canvasRef} className="hidden" />
        </div>
    );
}

export default CameraCapture;

