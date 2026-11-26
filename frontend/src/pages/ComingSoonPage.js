import { Link } from 'react-router-dom';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Rocket, ArrowLeft } from 'lucide-react';

const COPY = {
    providers: {
        title: 'Logistics companies are coming soon',
        body: 'Carrier listings, rate cards and logistics-company dispatch open in the next phase. Until then, deliveries go to verified independent riders and drivers near your pickup.',
    },
    storage: {
        title: 'Storage booking is coming soon',
        body: 'Warehouse, cold-storage and fulfilment bookings open in the next phase.',
    },
    fleet: {
        title: 'Fleet management is coming soon',
        body: 'Managing your own riders and vehicles (bulk import, live fleet map, dispatch board) opens in the next phase.',
    },
    iot: {
        title: 'Device tracking is coming soon',
        body: 'GPS-tracker and sensor integrations open in the next phase.',
    },
};

export default function ComingSoonPage({ feature }) {
    const copy = COPY[feature] || { title: 'Coming soon', body: 'This feature is not available yet.' };
    return (
        <DashboardLayout>
            <div className="max-w-xl mx-auto py-16">
                <Card>
                    <CardContent className="p-8 text-center space-y-4" data-testid={`coming-soon-${feature}`}>
                        <div className="w-14 h-14 mx-auto rounded-full bg-primary/10 flex items-center justify-center">
                            <Rocket className="w-7 h-7 text-primary" />
                        </div>
                        <h1 className="text-xl font-semibold">{copy.title}</h1>
                        <p className="text-muted-foreground">{copy.body}</p>
                        <Button asChild variant="outline">
                            <Link to="/dashboard"><ArrowLeft className="w-4 h-4 mr-2" />Back to dashboard</Link>
                        </Button>
                    </CardContent>
                </Card>
            </div>
        </DashboardLayout>
    );
}

