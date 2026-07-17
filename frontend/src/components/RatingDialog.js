import { useState } from 'react';
import axios from 'axios';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Star, Loader2 } from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export function RatingDialog({ open, onOpenChange, orderId, onRated }) {
    const [rating, setRating] = useState(0);
    const [hoveredRating, setHoveredRating] = useState(0);
    const [review, setReview] = useState('');
    const [submitting, setSubmitting] = useState(false);

    const handleSubmit = async () => {
        if (rating === 0) {
            toast.error('Please select a rating');
            return;
        }

        setSubmitting(true);
        try {
            await axios.post(`${API}/orders/${orderId}/rate`, {
                rating,
                review: review.trim() || null
            });
            toast.success('Thank you for your feedback!');
            onOpenChange(false);
            if (onRated) onRated();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to submit rating');
        } finally {
            setSubmitting(false);
        }
    };

    const ratingLabels = {
        1: 'Poor',
        2: 'Fair',
        3: 'Good',
        4: 'Very Good',
        5: 'Excellent'
    };

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-sm">
                <DialogHeader>
                    <DialogTitle className="text-center font-heading">Rate Your Delivery</DialogTitle>
                    <DialogDescription className="text-center">
                        How was your experience with this delivery?
                    </DialogDescription>
                </DialogHeader>

                <div className="py-6 space-y-6">
                    {/* Star Rating */}
                    <div className="text-center">
                        <div className="flex justify-center gap-2 mb-2">
                            {[1, 2, 3, 4, 5].map((star) => (
                                <button
                                    key={star}
                                    type="button"
                                    onClick={() => setRating(star)}
                                    onMouseEnter={() => setHoveredRating(star)}
                                    onMouseLeave={() => setHoveredRating(0)}
                                    className="focus:outline-none transition-transform hover:scale-110"
                                    data-testid={`star-${star}`}
                                >
                                    <Star
                                        className={`w-10 h-10 transition-colors ${
                                            star <= (hoveredRating || rating)
                                                ? 'fill-yellow-400 text-yellow-400'
                                                : 'text-gray-300'
                                        }`}
                                    />
                                </button>
                            ))}
                        </div>
                        {(hoveredRating || rating) > 0 && (
                            <p className="text-sm font-medium text-primary">
                                {ratingLabels[hoveredRating || rating]}
                            </p>
                        )}
                    </div>

                    {/* Review Text */}
                    <div className="space-y-2">
                        <label className="text-sm font-medium">
                            Write a review (optional)
                        </label>
                        <Textarea
                            placeholder="Share your experience with the driver..."
                            value={review}
                            onChange={(e) => setReview(e.target.value)}
                            className="rounded-sm resize-none"
                            rows={3}
                            data-testid="review-textarea"
                        />
                    </div>
                </div>

                <DialogFooter className="gap-2">
                    <Button 
                        variant="outline" 
                        onClick={() => onOpenChange(false)}
                        className="flex-1"
                    >
                        Maybe Later
                    </Button>
                    <Button 
                        onClick={handleSubmit}
                        disabled={submitting || rating === 0}
                        className="flex-1 rounded-sm"
                        data-testid="submit-rating-btn"
                    >
                        {submitting ? (
                            <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                            'Submit Rating'
                        )}
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
