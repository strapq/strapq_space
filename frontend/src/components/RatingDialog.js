import { useState, useEffect } from 'react';
import axios from 'axios';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Star, Loader2, HeartHandshake } from 'lucide-react';
import { toast } from 'sonner';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const LABELS = { 1: 'Poor', 2: 'Fair', 3: 'Good', 4: 'Very Good', 5: 'Excellent' };

/**
 * Rate the driver after delivery, then (optionally) add them to "My Drivers" with a preferred name
 * so future requests can go straight to them. The driver is told they have a new customer.
 */
export function RatingDialog({ open, onOpenChange, orderId, driverId, driverName, alreadySaved = false, onRated }) {
    const [rating, setRating] = useState(0);
    const [hovered, setHovered] = useState(0);
    const [review, setReview] = useState('');
    const [submitting, setSubmitting] = useState(false);
    const [step, setStep] = useState('rate');          // rate | save
    const [preferredName, setPreferredName] = useState('');

    useEffect(() => {
        if (open) {
            setRating(0); setHovered(0); setReview(''); setStep('rate');
            setPreferredName((driverName || '').split(' ')[0] || '');
        }
    }, [open, driverName]);

    const submitRating = async () => {
        if (!rating) return toast.error('Please select a rating');
        setSubmitting(true);
        try {
            await axios.post(`${API}/orders/${orderId}/rate`, { rating, review: review.trim() || null });
            toast.success('Thank you for your feedback!');
            onRated?.();
            if (driverId && !alreadySaved && rating >= 3) setStep('save');
            else onOpenChange(false);
        } catch (error) {
            toast.error(apiError(error, 'Failed to submit rating'));
        } finally {
            setSubmitting(false);
        }
    };

    const saveDriver = async () => {
        const name = preferredName.trim() || driverName || 'My driver';
        setSubmitting(true);
        try {
            await axios.post(`${API}/my-drivers`, { driver_id: driverId, preferred_name: name, order_id: orderId });
            toast.success(`${name} added to My Drivers`);
            onRated?.();
            onOpenChange(false);
        } catch (error) {
            toast.error(apiError(error, 'Could not add the driver'));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-sm">
                {step === 'save' ? (
                    <>
                        <DialogHeader>
                            <div className="w-12 h-12 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center mx-auto mb-2">
                                <HeartHandshake className="w-6 h-6" />
                            </div>
                            <DialogTitle className="text-center font-heading">Add {driverName?.split(' ')[0] || 'this driver'} to My Drivers?</DialogTitle>
                            <DialogDescription className="text-center">
                                Send them requests directly next time — for now or later, alone or with all drivers.
                            </DialogDescription>
                        </DialogHeader>
                        <div className="py-3 space-y-2">
                            <label className="text-sm font-medium">Save as</label>
                            <Input value={preferredName} onChange={(e) => setPreferredName(e.target.value)} maxLength={100}
                                placeholder="e.g. Emeka (van)" className="rounded-sm" data-testid="preferred-driver-name" />
                        </div>
                        <DialogFooter className="gap-2">
                            <Button variant="outline" onClick={() => onOpenChange(false)} className="flex-1">Not now</Button>
                            <Button onClick={saveDriver} disabled={submitting} className="flex-1 rounded-sm" data-testid="save-driver-btn">
                                {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Add driver'}
                            </Button>
                        </DialogFooter>
                    </>
                ) : (
                    <>
                        <DialogHeader>
                            <DialogTitle className="text-center font-heading">Rate Your Delivery</DialogTitle>
                            <DialogDescription className="text-center">
                                How was your experience{driverName ? ` with ${driverName.split(' ')[0]}` : ' with this delivery'}?
                            </DialogDescription>
                        </DialogHeader>
                        <div className="py-6 space-y-6">
                            <div className="text-center">
                                <div className="flex justify-center gap-2 mb-2">
                                    {[1, 2, 3, 4, 5].map((star) => (
                                        <button key={star} type="button" onClick={() => setRating(star)}
                                            onMouseEnter={() => setHovered(star)} onMouseLeave={() => setHovered(0)}
                                            className="focus:outline-none transition-transform hover:scale-110" data-testid={`star-${star}`}>
                                            <Star className={`w-10 h-10 transition-colors ${star <= (hovered || rating) ? 'fill-yellow-400 text-yellow-400' : 'text-gray-300'}`} />
                                        </button>
                                    ))}
                                </div>
                                {(hovered || rating) > 0 && <p className="text-sm font-medium text-primary">{LABELS[hovered || rating]}</p>}
                            </div>
                            <div className="space-y-2">
                                <label className="text-sm font-medium">Write a review (optional)</label>
                                <Textarea placeholder="Share your experience with the driver..." value={review}
                                    onChange={(e) => setReview(e.target.value)} className="rounded-sm resize-none" rows={3} data-testid="review-textarea" />
                            </div>
                        </div>
                        <DialogFooter className="gap-2">
                            <Button variant="outline" onClick={() => onOpenChange(false)} className="flex-1">Maybe Later</Button>
                            <Button onClick={submitRating} disabled={submitting || rating === 0} className="flex-1 rounded-sm" data-testid="submit-rating-btn">
                                {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Submit Rating'}
                            </Button>
                        </DialogFooter>
                    </>
                )}
            </DialogContent>
        </Dialog>
    );
}

export default RatingDialog;
