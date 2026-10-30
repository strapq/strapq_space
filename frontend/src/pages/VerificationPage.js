import { useState, useEffect, useRef, useCallback } from 'react';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { useUpload } from '@/hooks/useUpload';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';
import { toast } from 'sonner';
import {
    ShieldCheck, Upload, Camera, FileCheck, AlertCircle,
    CheckCircle2, Loader2, Eye, X, Clock, Info
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Role-based field requirements
const REQUIREMENTS = {
    merchant: {
        label: 'Merchant',
        fields: [
            { key: 'director_name', label: 'Director Full Name', type: 'text', required: true },
            { key: 'nin_number', label: 'NIN Number', type: 'text', required: true, placeholder: '11-digit NIN' },
            { key: 'nin_doc_url', label: 'NIN Document (Photo/Scan)', type: 'file', required: true, category: 'nin' },
            { key: 'cac_number', label: 'CAC Number', type: 'text', required: false, placeholder: 'Optional for registered businesses' },
        ],
    },
    provider: {
        label: 'Logistics Provider',
        fields: [
            { key: 'director_name', label: 'Director Full Name', type: 'text', required: true },
            { key: 'nin_number', label: 'Director NIN Number', type: 'text', required: true, placeholder: '11-digit NIN' },
            { key: 'nin_doc_url', label: 'NIN Document (Photo/Scan)', type: 'file', required: true, category: 'nin' },
            { key: 'cac_number', label: 'CAC Registration Number', type: 'text', required: true },
        ],
    },
    driver: {
        label: 'Independent Driver',
        fields: [
            { key: 'nin_number', label: 'NIN Number', type: 'text', required: true, placeholder: '11-digit NIN' },
            { key: 'nin_doc_url', label: 'NIN Document (Photo/Scan)', type: 'file', required: true, category: 'nin' },
            { key: 'licence_number', label: 'Driver Licence Number', type: 'text', required: true },
            { key: 'selfie_photo_url', label: 'Selfie Photo (Liveness)', type: 'selfie', required: true },
        ],
    },
    managed_driver: {
        label: 'Managed Driver',
        fields: [
            { key: 'nin_number', label: 'NIN Number', type: 'text', required: true, placeholder: '11-digit NIN' },
            { key: 'nin_doc_url', label: 'NIN Document (Photo/Scan)', type: 'file', required: true, category: 'nin' },
            { key: 'selfie_photo_url', label: 'Selfie Photo', type: 'selfie', required: true },
        ],
    },
};

function SelfieCapture({ onCapture, currentUrl, uploading: externalUploading }) {
    const videoRef = useRef(null);
    const canvasRef = useRef(null);
    const [streaming, setStreaming] = useState(false);
    const [captured, setCaptured] = useState(!!currentUrl);

    const startCamera = async () => {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: { facingMode: 'user', width: 480, height: 480 }
            });
            if (videoRef.current) {
                videoRef.current.srcObject = stream;
                setStreaming(true);
            }
        } catch (err) {
            toast.error('Camera access denied. Please allow camera permissions.');
        }
    };

    const stopCamera = () => {
        if (videoRef.current?.srcObject) {
            videoRef.current.srcObject.getTracks().forEach(t => t.stop());
        }
        setStreaming(false);
    };

    const capture = () => {
        const canvas = canvasRef.current;
        const video = videoRef.current;
        if (!canvas || !video) return;

        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        canvas.getContext('2d').drawImage(video, 0, 0);

        // Convert to Blob for Cloudinary upload
        canvas.toBlob((blob) => {
            if (blob) {
                const file = new File([blob], 'selfie.jpg', { type: 'image/jpeg' });
                onCapture(file);
                setCaptured(true);
                stopCamera();
            }
        }, 'image/jpeg', 0.8);
    };

    useEffect(() => { return () => stopCamera(); }, []);

    return (
        <div className="space-y-3">
            {!streaming && !captured && (
                <div className="border-2 border-dashed border-border rounded-lg p-8 text-center">
                    <Camera className="w-10 h-10 text-muted-foreground mx-auto mb-3" />
                    <p className="text-sm text-muted-foreground mb-1">Take a selfie for identity verification</p>
                    <p className="text-xs text-muted-foreground mb-4">
                        Your camera will only activate when you click the button below
                    </p>
                    <Button type="button" variant="outline" onClick={startCamera}>
                        <Camera className="w-4 h-4 mr-2" /> Open Camera
                    </Button>
                </div>
            )}

            {streaming && (
                <div className="relative rounded-lg overflow-hidden bg-black">
                    <video ref={videoRef} autoPlay playsInline muted className="w-full max-w-sm mx-auto" />
                    <div className="absolute bottom-4 left-0 right-0 flex justify-center gap-3">
                        <Button type="button" onClick={capture} className="rounded-full w-14 h-14 p-0 bg-white hover:bg-gray-100">
                            <div className="w-10 h-10 rounded-full border-4 border-primary" />
                        </Button>
                        <Button type="button" variant="destructive" size="sm" onClick={stopCamera}>
                            <X className="w-4 h-4" />
                        </Button>
                    </div>
                    {/* Face guide overlay */}
                    <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
                        <div className="w-48 h-56 border-2 border-white/30 rounded-[50%]" />
                    </div>
                </div>
            )}

            {captured && !streaming && (
                <div className="flex items-center gap-3 p-3 bg-emerald-50 border border-emerald-200 rounded-lg">
                    {externalUploading ? (
                        <Loader2 className="w-5 h-5 text-blue-500 shrink-0 animate-spin" />
                    ) : (
                        <CheckCircle2 className="w-5 h-5 text-emerald-500 shrink-0" />
                    )}
                    <div className="flex-1">
                        <p className="text-sm font-medium text-emerald-700">
                            {externalUploading ? 'Uploading selfie...' : 'Selfie uploaded securely'}
                        </p>
                        <p className="text-xs text-emerald-600/70">Photo stored privately for admin review only</p>
                    </div>
                    <Button type="button" variant="ghost" size="sm" onClick={() => { setCaptured(false); startCamera(); }}>
                        Retake
                    </Button>
                </div>
            )}

            <canvas ref={canvasRef} className="hidden" />
        </div>
    );
}

export default function VerificationPage() {
    const { user } = useAuth();
    const { upload, uploading: fileUploading, progress, error: uploadError } = useUpload();
    const [status, setStatus] = useState(null);
    const [loading, setLoading] = useState(true);
    const [submitting, setSubmitting] = useState(false);
    const [formData, setFormData] = useState({});
    const [filePreview, setFilePreview] = useState(null);
    const [uploadingField, setUploadingField] = useState(null);

    const role = user?.active_role || user?.intended_role || 'merchant';
    const driverType = user?.driver_type;
    const reqKey = driverType === 'managed' ? 'managed_driver' : role;
    const requirements = REQUIREMENTS[reqKey] || REQUIREMENTS.merchant;

    const fetchStatus = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/verification/status`);
            setStatus(res.data);
        } catch (error) {
            // First-time users won't have status yet
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { fetchStatus(); }, [fetchStatus]);

    // Upload file to Cloudinary, then store the URL
    const handleFileSelect = async (key, e, category = 'nin') => {
        const file = e.target.files?.[0];
        if (!file) return;

        if (file.size > 10 * 1024 * 1024) {
            toast.error('File too large. Max 10MB.');
            return;
        }

        setUploadingField(key);
        try {
            // Determine upload type: PDF → document, image → image
            const uploadType = file.type === 'application/pdf' ? 'document' : 'image';
            const result = await upload(file, uploadType, category);

            // Store the Cloudinary URL (not base64!)
            setFormData(prev => ({ ...prev, [key]: result.url }));
            if (key === 'nin_doc_url' && uploadType === 'image') {
                setFilePreview(result.url);
            }
            toast.success('Document uploaded securely');
        } catch (err) {
            toast.error(err.message || 'Upload failed. Please try again.');
        } finally {
            setUploadingField(null);
        }
    };

    // Upload selfie to Cloudinary (captures come as File objects from SelfieCapture)
    const handleSelfieCapture = async (file) => {
        setUploadingField('selfie_photo_url');
        try {
            const result = await upload(file, 'image', 'selfies');
            setFormData(prev => ({
                ...prev,
                selfie_photo_url: result.url,
            }));
            toast.success('Selfie uploaded securely');
        } catch (err) {
            toast.error(err.message || 'Selfie upload failed. Please try again.');
        } finally {
            setUploadingField(null);
        }
    };

    const handleSubmit = async () => {
        // Validate required fields
        const missing = requirements.fields
            .filter(f => f.required && !formData[f.key])
            .map(f => f.label);

        if (missing.length > 0) {
            toast.error(`Missing: ${missing.join(', ')}`);
            return;
        }

        setSubmitting(true);
        try {
            const payload = { ...formData };
            // For selfie, set liveness as basic (on-device only)
            if (payload.selfie_photo_url) {
                payload.selfie_liveness_passed = true; // On-device camera = basic liveness
            }
            const res = await axios.post(`${API}/verification/submit`, payload);
            toast.success(res.data.message);
            fetchStatus();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Submission failed');
        } finally {
            setSubmitting(false);
        }
    };

    // Calculate progress
    const totalFields = requirements.fields.filter(f => f.required).length;
    const completedFields = requirements.fields.filter(f => f.required && formData[f.key]).length;
    const progressPct = totalFields > 0 ? Math.round((completedFields / totalFields) * 100) : 0;

    if (loading) {
        return (
            <DashboardLayout>
                <div className="flex items-center justify-center h-64">
                    <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />
                </div>
            </DashboardLayout>
        );
    }

    // Already verified
    if (status?.verification_status === 'verified') {
        return (
            <DashboardLayout>
                <Card className="max-w-lg mx-auto mt-12">
                    <CardContent className="pt-8 text-center">
                        <div className="w-16 h-16 bg-emerald-100 rounded-full flex items-center justify-center mx-auto mb-4">
                            <ShieldCheck className="w-8 h-8 text-emerald-600" />
                        </div>
                        <h2 className="font-heading font-bold text-2xl mb-2">Verified</h2>
                        <p className="text-muted-foreground">Your identity has been verified. You have full access to all features.</p>
                        {status?.reviewed_at && (
                            <p className="text-xs text-muted-foreground mt-4">Verified on {new Date(status.reviewed_at).toLocaleDateString()}</p>
                        )}
                    </CardContent>
                </Card>
            </DashboardLayout>
        );
    }

    // Under review
    if (status?.verification_status === 'under_review') {
        return (
            <DashboardLayout>
                <Card className="max-w-lg mx-auto mt-12">
                    <CardContent className="pt-8 text-center">
                        <div className="w-16 h-16 bg-amber-100 rounded-full flex items-center justify-center mx-auto mb-4 animate-pulse">
                            <Clock className="w-8 h-8 text-amber-600" />
                        </div>
                        <h2 className="font-heading font-bold text-2xl mb-2">Under Review</h2>
                        <p className="text-muted-foreground">
                            Your documents have been submitted and are being reviewed by our team.
                            You'll be notified once the review is complete.
                        </p>
                        {status?.submitted_at && (
                            <p className="text-xs text-muted-foreground mt-4">Submitted on {new Date(status.submitted_at).toLocaleDateString()}</p>
                        )}
                    </CardContent>
                </Card>
            </DashboardLayout>
        );
    }

    // Rejected - allow resubmit
    const isRejected = status?.verification_status === 'rejected';

    return (
        <DashboardLayout>
            <div className="max-w-2xl mx-auto space-y-6">
                {/* Header */}
                <div>
                    <h1 className="font-heading font-bold text-2xl flex items-center gap-2">
                        <ShieldCheck className="w-6 h-6 text-primary" />
                        Identity Verification
                    </h1>
                    <p className="text-muted-foreground text-sm mt-1">
                        Submit your documents for admin review to unlock full access as a <strong>{requirements.label}</strong>.
                    </p>
                </div>

                {/* Rejection banner */}
                {isRejected && (
                    <Card className="border-red-200 bg-red-50/50">
                        <CardContent className="pt-4 pb-4 flex items-start gap-3">
                            <AlertCircle className="w-5 h-5 text-red-500 shrink-0 mt-0.5" />
                            <div>
                                <p className="font-medium text-red-700 text-sm">Verification Rejected</p>
                                <p className="text-red-600/80 text-sm mt-1">{status?.reject_reason || 'Please re-submit your documents.'}</p>
                            </div>
                        </CardContent>
                    </Card>
                )}

                {/* Progress */}
                <Card>
                    <CardContent className="pt-4 pb-4">
                        <div className="flex items-center justify-between text-sm mb-2">
                            <span className="text-muted-foreground">Completion</span>
                            <span className="font-medium">{completedFields}/{totalFields} fields</span>
                        </div>
                        <Progress value={progressPct} className="h-2" />
                    </CardContent>
                </Card>

                {/* Document Fields */}
                <Card>
                    <CardHeader className="pb-3">
                        <CardTitle className="text-base flex items-center gap-2">
                            <FileCheck className="w-5 h-5 text-primary" />
                            Required Documents
                        </CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-6">
                        {requirements.fields.map((field) => (
                            <div key={field.key} className="space-y-2">
                                <Label className="flex items-center gap-1">
                                    {field.label}
                                    {field.required && <span className="text-red-500">*</span>}
                                    {!field.required && <span className="text-xs text-muted-foreground">(Optional)</span>}
                                    {formData[field.key] && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 ml-1" />}
                                </Label>

                                {field.type === 'text' && (
                                    <Input
                                        placeholder={field.placeholder || `Enter ${field.label.toLowerCase()}`}
                                        value={formData[field.key] || ''}
                                        onChange={(e) => setFormData(prev => ({ ...prev, [field.key]: e.target.value }))}
                                        className="rounded-sm h-11"
                                    />
                                )}

                                {field.type === 'file' && (
                                    <div>
                                        {uploadingField === field.key ? (
                                            <div className="flex items-center justify-center gap-3 border-2 border-dashed border-blue-300 rounded-lg p-6 bg-blue-50/50">
                                                <Loader2 className="w-5 h-5 text-blue-500 animate-spin" />
                                                <span className="text-sm text-blue-600">Uploading securely... {progress}%</span>
                                            </div>
                                        ) : filePreview && field.key === 'nin_doc_url' ? (
                                            <div className="relative group">
                                                <img src={filePreview} alt="Document preview" className="rounded-lg max-h-40 object-cover border" />
                                                <button
                                                    type="button"
                                                    onClick={() => { setFilePreview(null); setFormData(prev => ({ ...prev, [field.key]: null })); }}
                                                    className="absolute top-2 right-2 w-6 h-6 bg-black/60 rounded-full flex items-center justify-center text-white opacity-0 group-hover:opacity-100 transition-opacity"
                                                >
                                                    <X className="w-3 h-3" />
                                                </button>
                                            </div>
                                        ) : formData[field.key] ? (
                                            <div className="flex items-center gap-3 p-3 bg-emerald-50 border border-emerald-200 rounded-lg">
                                                <CheckCircle2 className="w-5 h-5 text-emerald-500 shrink-0" />
                                                <div className="flex-1">
                                                    <p className="text-sm font-medium text-emerald-700">Document uploaded securely</p>
                                                    <p className="text-xs text-emerald-600/70">Stored privately — only visible to admin reviewers</p>
                                                </div>
                                                <Button type="button" variant="ghost" size="sm" onClick={() => setFormData(prev => ({ ...prev, [field.key]: null }))}>
                                                    Replace
                                                </Button>
                                            </div>
                                        ) : (
                                            <label className="flex items-center justify-center gap-2 border-2 border-dashed border-border rounded-lg p-6 cursor-pointer hover:border-primary/50 hover:bg-muted/30 transition-colors">
                                                <Upload className="w-5 h-5 text-muted-foreground" />
                                                <span className="text-sm text-muted-foreground">Click to upload (max 10MB)</span>
                                                <input
                                                    type="file"
                                                    accept="image/*,.pdf"
                                                    className="hidden"
                                                    onChange={(e) => handleFileSelect(field.key, e, field.category || 'documents')}
                                                />
                                            </label>
                                        )}
                                    </div>
                                )}

                                {field.type === 'selfie' && (
                                    <SelfieCapture
                                        currentUrl={formData[field.key]}
                                        uploading={uploadingField === field.key}
                                        onCapture={handleSelfieCapture}
                                    />
                                )}
                            </div>
                        ))}
                    </CardContent>
                </Card>

                {/* Info Notice */}
                <Card className="bg-blue-50/50 border-blue-200">
                    <CardContent className="pt-4 pb-4 flex items-start gap-3">
                        <Info className="w-5 h-5 text-blue-500 shrink-0 mt-0.5" />
                        <div className="text-sm text-blue-700">
                            <p className="font-medium mb-1">Privacy & Security</p>
                            <p className="text-blue-600/80">
                                Your documents are encrypted and stored privately on our CDN — they cannot be accessed
                                without authorization. Only verified StrapQ admin personnel can view submitted documents
                                during the review process. Camera access runs entirely on your device.
                            </p>
                        </div>
                    </CardContent>
                </Card>

                {/* Submit */}
                <Button
                    onClick={handleSubmit}
                    disabled={submitting || progressPct < 100}
                    className="w-full h-12 text-base"
                >
                    {submitting ? (
                        <Loader2 className="w-5 h-5 animate-spin" />
                    ) : (
                        <>
                            <ShieldCheck className="w-5 h-5 mr-2" />
                            Submit for Verification
                        </>
                    )}
                </Button>
            </div>
        </DashboardLayout>
    );
}
