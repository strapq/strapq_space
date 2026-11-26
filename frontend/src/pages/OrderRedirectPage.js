import { useEffect, useState } from 'react';
import { useParams, Navigate, Link } from 'react-router-dom';
import axios from 'axios';
import { Loader2, AlertCircle } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { DriverOffersPanel } from '@/components/orders/DriverRecommendations';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const SEARCHING_STATUSES = ['pending', 'dispatched'];

/**
 * /orders/:orderId — target of in-app notification links (e.g. "Driver at pickup").
 * While the merchant's order is still looking for a driver it shows the live offers
 * (price asks, auto-search); otherwise it lands on the tracking page with the handover panel.
 */
export default function OrderRedirectPage() {
    const { orderId } = useParams();
    const [target, setTarget] = useState(null);
    const [failed, setFailed] = useState(false);
    const [showOffers, setShowOffers] = useState(false);

    useEffect(() => {
        const toTracking = () => axios.get(`${API}/orders/${orderId}/handover`)
            .then((r) => setTarget(`/track/${r.data.tracking_code}`))
            .catch(() => setFailed(true));
        axios.get(`${API}/orders/${orderId}/offers`)
            .then((r) => {
                if (!r.data.accepted && SEARCHING_STATUSES.includes(r.data.order_status)) setShowOffers(true);
                else toTracking();
            })
            .catch(toTracking);
    }, [orderId]);

    if (target) return <Navigate to={target} replace />;

    if (showOffers) {
        return (
            <DashboardLayout>
                <div className="max-w-2xl mx-auto space-y-4">
                    <h1 className="font-heading font-bold text-2xl">Finding your driver</h1>
                    <DriverOffersPanel orderId={orderId} />
                </div>
            </DashboardLayout>
        );
    }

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
