import { useState, useEffect } from 'react';
import { useSearchParams, useNavigate, Link } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { 
    CheckCircle2, 
    XCircle, 
    Loader2,
    Package,
    ArrowRight
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function PaymentCallbackPage() {
    const [searchParams] = useSearchParams();
    const navigate = useNavigate();
    const [status, setStatus] = useState('verifying'); // verifying, success, failed
    const [paymentData, setPaymentData] = useState(null);

    const reference = searchParams.get('reference') || searchParams.get('trxref');

    useEffect(() => {
        if (reference) {
            verifyPayment();
        } else {
            setStatus('failed');
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [reference]);

    const verifyPayment = async () => {
        try {
            const response = await axios.get(`${API}/payments/verify/${reference}`);
            if (response.data.status === 'success') {
                setStatus('success');
                setPaymentData(response.data);
            } else {
                setStatus('failed');
            }
        } catch (error) {
            console.error('Payment verification error:', error);
            setStatus('failed');
        }
    };

    const formatNaira = (amount) => {
        return new Intl.NumberFormat('en-NG', {
            style: 'currency',
            currency: 'NGN',
            minimumFractionDigits: 0
        }).format(amount);
    };

    return (
        <div className="min-h-screen bg-background flex items-center justify-center p-4">
            <Card className="max-w-md w-full rounded-sm">
                <CardContent className="py-12 text-center">
                    {status === 'verifying' && (
                        <>
                            <Loader2 className="w-16 h-16 mx-auto text-primary animate-spin mb-6" />
                            <h2 className="font-heading font-bold text-2xl mb-2">Verifying Payment</h2>
                            <p className="text-muted-foreground">
                                Please wait while we confirm your payment...
                            </p>
                        </>
                    )}

                    {status === 'success' && (
                        <>
                            <div className="w-20 h-20 mx-auto bg-green-100 rounded-full flex items-center justify-center mb-6">
                                <CheckCircle2 className="w-10 h-10 text-green-600" />
                            </div>
                            <h2 className="font-heading font-bold text-2xl mb-2 text-green-700">Payment Successful!</h2>
                            <p className="text-muted-foreground mb-6">
                                Your payment of {paymentData?.amount ? formatNaira(paymentData.amount) : ''} has been confirmed.
                            </p>
                            {paymentData?.reference && (
                                <p className="text-sm text-muted-foreground mb-6">
                                    Reference: <code className="bg-muted px-2 py-1 rounded">{paymentData.reference}</code>
                                </p>
                            )}
                            <div className="flex flex-col gap-3">
                                <Button 
                                    onClick={() => navigate('/orders')} 
                                    className="rounded-sm"
                                    data-testid="view-orders-btn"
                                >
                                    View My Orders <ArrowRight className="w-4 h-4 ml-2" />
                                </Button>
                                <Button 
                                    variant="outline"
                                    onClick={() => navigate('/dashboard')} 
                                    className="rounded-sm"
                                >
                                    Go to Dashboard
                                </Button>
                            </div>
                        </>
                    )}

                    {status === 'failed' && (
                        <>
                            <div className="w-20 h-20 mx-auto bg-red-100 rounded-full flex items-center justify-center mb-6">
                                <XCircle className="w-10 h-10 text-red-600" />
                            </div>
                            <h2 className="font-heading font-bold text-2xl mb-2 text-red-700">Payment Failed</h2>
                            <p className="text-muted-foreground mb-6">
                                We couldn't verify your payment. Please try again or contact support.
                            </p>
                            {reference && (
                                <p className="text-sm text-muted-foreground mb-6">
                                    Reference: <code className="bg-muted px-2 py-1 rounded">{reference}</code>
                                </p>
                            )}
                            <div className="flex flex-col gap-3">
                                <Button 
                                    onClick={() => navigate('/orders/new')} 
                                    className="rounded-sm"
                                >
                                    Try Again
                                </Button>
                                <Button 
                                    variant="outline"
                                    onClick={() => navigate('/dashboard')} 
                                    className="rounded-sm"
                                >
                                    Go to Dashboard
                                </Button>
                            </div>
                        </>
                    )}
                </CardContent>
            </Card>
        </div>
    );
}
