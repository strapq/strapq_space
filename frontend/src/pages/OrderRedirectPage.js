import { useEffect, useState } from 'react';
import { useParams, Navigate, Link } from 'react-router-dom';
import axios from 'axios';
import { Loader2, AlertCircle } from 'lucide-react';
import { Button } from '@/components/ui/button';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * /orders/:orderId — target of in-app notification links (e.g. "Driver at pickup").
 * Resolves the order id to its tracking code and lands on the tracking page,
 * where the handover panel lives.
 */
export default function OrderRedirectPage() {
    const { orderId } = useParams();
    const [target, setTarget] = useState(null);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        axios.get(`${API}/orders/${orderId}/handover`)
            .then((r) => setTarget(`/track/${r.data.tracking_code}`))
            .catch(() => setFailed(true));
    }, [orderId]);

    if (target) return <Navigate to={target} replace />;

    return (
        <div className="min-h-screen flex items-center justify-center bg-background p-4">
            {failed ? (
                <div className="text-center">
                    <AlertCircle className="w-10 h-10 mx-auto text-red-500 mb-3" />
                    <p className="font-medium mb-4">We couldn&apos;t open that order.</p>
                    <Link to="/orders"><Button variant="outline" className="rounded-sm">Go to orders</Button></Link>
                </div>
            ) : (
                <Loader2 className="w-8 h-8 animate-spin text-primary" />
            )}
        </div>
    );
}
