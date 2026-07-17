import { useState, useRef, useEffect } from 'react';
import axios from 'axios';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Badge } from '@/components/ui/badge';
import { 
    QrCode, 
    Camera, 
    Keyboard, 
    CheckCircle2, 
    Loader2,
    AlertCircle,
    Package,
    Truck
} from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export function QRHandshakeDialog({ open, onOpenChange, orderId, codeType, onVerified }) {
    const [mode, setMode] = useState('camera');
    const [manualCode, setManualCode] = useState('');
    const [scanning, setScanning] = useState(false);
    const [verifying, setVerifying] = useState(false);
    const [cameraError, setCameraError] = useState(null);
    const videoRef = useRef(null);
    const canvasRef = useRef(null);
    const streamRef = useRef(null);
    const animationRef = useRef(null);

    // Cleanup camera on unmount or dialog close
    useEffect(() => {
        if (!open) {
            stopCamera();
        }
        return () => stopCamera();
    }, [open]);

    const startCamera = async () => {
        try {
            setCameraError(null);
            const stream = await navigator.mediaDevices.getUserMedia({
                video: { facingMode: 'environment' }
            });
            streamRef.current = stream;
            
            if (videoRef.current) {
                videoRef.current.srcObject = stream;
                videoRef.current.play();
                setScanning(true);
                scanQRCode();
            }
        } catch (error) {
            console.error('Camera error:', error);
            setCameraError('Unable to access camera. Please use manual code entry.');
            setMode('manual');
        }
    };

    const stopCamera = () => {
        if (streamRef.current) {
            streamRef.current.getTracks().forEach(track => track.stop());
            streamRef.current = null;
        }
        if (animationRef.current) {
            cancelAnimationFrame(animationRef.current);
            animationRef.current = null;
        }
        setScanning(false);
    };

    const scanQRCode = () => {
        if (!videoRef.current || !canvasRef.current) return;
        
        const video = videoRef.current;
        const canvas = canvasRef.current;
        const ctx = canvas.getContext('2d');
        
        const scan = () => {
            if (video.readyState === video.HAVE_ENOUGH_DATA && scanning) {
                canvas.width = video.videoWidth;
                canvas.height = video.videoHeight;
                ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
                
                // Get image data for QR detection
                const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
                
                // Simple pattern detection (in production, use jsQR or similar library)
                // For now, we'll rely on manual entry as fallback
                // The camera view serves as visual feedback
            }
            
            if (scanning) {
                animationRef.current = requestAnimationFrame(scan);
            }
        };
        
        scan();
    };

    const verifyCode = async (code) => {
        if (!code || code.length < 6) {
            toast.error('Please enter a valid 8-character code');
            return;
        }
        
        setVerifying(true);
        try {
            await axios.post(`${API}/orders/${orderId}/verify-qr`, {
                code: code.toUpperCase(),
                code_type: codeType
            });
            
            toast.success(`${codeType === 'pickup' ? 'Pickup' : 'Delivery'} verified successfully!`);
            stopCamera();
            onOpenChange(false);
            if (onVerified) onVerified();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Invalid verification code');
        } finally {
            setVerifying(false);
        }
    };

    const handleManualSubmit = (e) => {
        e.preventDefault();
        verifyCode(manualCode);
    };

    return (
        <Dialog open={open} onOpenChange={(val) => {
            if (!val) stopCamera();
            onOpenChange(val);
        }}>
            <DialogContent className="max-w-md">
                <DialogHeader>
                    <DialogTitle className="font-heading flex items-center gap-2">
                        <QrCode className="w-5 h-5" />
                        {codeType === 'pickup' ? 'Verify Pickup' : 'Verify Delivery'}
                    </DialogTitle>
                    <DialogDescription>
                        {codeType === 'pickup' 
                            ? 'Scan the QR code or enter the code shown by the customer to confirm pickup'
                            : 'Scan the QR code or enter the code shown by the driver to confirm delivery'}
                    </DialogDescription>
                </DialogHeader>

                <Tabs value={mode} onValueChange={(val) => {
                    setMode(val);
                    if (val === 'camera') {
                        startCamera();
                    } else {
                        stopCamera();
                    }
                }}>
                    <TabsList className="grid grid-cols-2 w-full rounded-sm">
                        <TabsTrigger value="camera" className="rounded-sm">
                            <Camera className="w-4 h-4 mr-2" />
                            Camera
                        </TabsTrigger>
                        <TabsTrigger value="manual" className="rounded-sm">
                            <Keyboard className="w-4 h-4 mr-2" />
                            Manual
                        </TabsTrigger>
                    </TabsList>

                    <TabsContent value="camera" className="mt-4">
                        {cameraError ? (
                            <div className="p-6 text-center">
                                <AlertCircle className="w-12 h-12 mx-auto text-amber-500 mb-4" />
                                <p className="text-muted-foreground">{cameraError}</p>
                                <Button 
                                    variant="outline" 
                                    className="mt-4"
                                    onClick={() => setMode('manual')}
                                >
                                    Use Manual Entry
                                </Button>
                            </div>
                        ) : (
                            <div className="space-y-4">
                                <div className="relative aspect-square bg-black rounded-sm overflow-hidden">
                                    <video 
                                        ref={videoRef}
                                        className="w-full h-full object-cover"
                                        playsInline
                                        muted
                                    />
                                    <canvas ref={canvasRef} className="hidden" />
                                    
                                    {/* Scanning overlay */}
                                    <div className="absolute inset-0 flex items-center justify-center">
                                        <div className="w-48 h-48 border-2 border-white/50 rounded-lg relative">
                                            <div className="absolute top-0 left-0 w-8 h-8 border-t-4 border-l-4 border-primary rounded-tl-lg" />
                                            <div className="absolute top-0 right-0 w-8 h-8 border-t-4 border-r-4 border-primary rounded-tr-lg" />
                                            <div className="absolute bottom-0 left-0 w-8 h-8 border-b-4 border-l-4 border-primary rounded-bl-lg" />
                                            <div className="absolute bottom-0 right-0 w-8 h-8 border-b-4 border-r-4 border-primary rounded-br-lg" />
                                            
                                            {/* Scanning line animation */}
                                            <div className="absolute left-0 right-0 h-0.5 bg-primary animate-scan" />
                                        </div>
                                    </div>
                                    
                                    {!scanning && (
                                        <div className="absolute inset-0 flex items-center justify-center bg-black/70">
                                            <Button onClick={startCamera}>
                                                <Camera className="w-4 h-4 mr-2" />
                                                Start Camera
                                            </Button>
                                        </div>
                                    )}
                                </div>
                                
                                <p className="text-sm text-center text-muted-foreground">
                                    Position the QR code within the frame
                                </p>
                                
                                {/* Manual entry fallback */}
                                <div className="pt-4 border-t">
                                    <form onSubmit={handleManualSubmit} className="flex gap-2">
                                        <Input
                                            placeholder="Or enter code manually"
                                            value={manualCode}
                                            onChange={(e) => setManualCode(e.target.value.toUpperCase())}
                                            className="rounded-sm font-mono tracking-widest"
                                            maxLength={8}
                                        />
                                        <Button 
                                            type="submit"
                                            disabled={verifying || manualCode.length < 6}
                                            className="rounded-sm"
                                        >
                                            {verifying ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Verify'}
                                        </Button>
                                    </form>
                                </div>
                            </div>
                        )}
                    </TabsContent>

                    <TabsContent value="manual" className="mt-4">
                        <form onSubmit={handleManualSubmit} className="space-y-4">
                            <div className="p-6 bg-secondary rounded-sm text-center">
                                <div className="w-16 h-16 mx-auto mb-4 bg-primary/10 rounded-full flex items-center justify-center">
                                    {codeType === 'pickup' ? (
                                        <Package className="w-8 h-8 text-primary" />
                                    ) : (
                                        <Truck className="w-8 h-8 text-primary" />
                                    )}
                                </div>
                                <p className="text-sm text-muted-foreground mb-4">
                                    Enter the 8-character verification code
                                </p>
                                <Input
                                    placeholder="XXXXXXXX"
                                    value={manualCode}
                                    onChange={(e) => setManualCode(e.target.value.toUpperCase())}
                                    className="rounded-sm font-mono text-2xl tracking-[0.5em] text-center h-14"
                                    maxLength={8}
                                    data-testid="manual-code-input"
                                />
                            </div>
                            
                            <Button 
                                type="submit"
                                className="w-full rounded-sm"
                                disabled={verifying || manualCode.length < 6}
                                data-testid="verify-code-btn"
                            >
                                {verifying ? (
                                    <Loader2 className="w-4 h-4 animate-spin mr-2" />
                                ) : (
                                    <CheckCircle2 className="w-4 h-4 mr-2" />
                                )}
                                Verify Code
                            </Button>
                        </form>
                    </TabsContent>
                </Tabs>
            </DialogContent>
        </Dialog>
    );
}

// QR Code Display Component (for showing QR to others)
export function QRCodeDisplay({ code, codeType, trackingCode }) {
    // Generate a simple visual representation of the code
    // In production, use a proper QR code library like qrcode.react
    
    return (
        <div className="text-center space-y-4">
            <div className="w-48 h-48 mx-auto bg-white border-2 rounded-sm flex items-center justify-center relative">
                {/* Simple placeholder - in production use actual QR */}
                <div className="grid grid-cols-6 gap-0.5 p-2">
                    {Array(36).fill(0).map((_, i) => (
                        <div 
                            key={i}
                            className={`w-4 h-4 rounded-sm ${
                                Math.random() > 0.5 ? 'bg-black' : 'bg-white'
                            }`}
                        />
                    ))}
                </div>
                
                {/* Center logo */}
                <div className="absolute inset-0 flex items-center justify-center">
                    <div className="w-12 h-12 bg-white rounded-sm flex items-center justify-center border">
                        <QrCode className="w-6 h-6 text-primary" />
                    </div>
                </div>
            </div>
            
            {/* Verification Code */}
            <div className="space-y-2">
                <Badge variant="outline" className="text-xs">
                    {codeType === 'pickup' ? 'Pickup Code' : 'Delivery Code'}
                </Badge>
                <div className="font-mono text-2xl tracking-[0.3em] font-bold">
                    {code}
                </div>
                <p className="text-sm text-muted-foreground">
                    Order: {trackingCode}
                </p>
            </div>
        </div>
    );
}
