import { useState, useEffect } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import {
    Building2, MapPin, Star, ShieldCheck, Calendar, Clock,
    Globe, Copy, Share2, Package, Truck, Warehouse, Users,
    ArrowRight, Loader2, ExternalLink, Handshake, CheckCircle2,
    Phone, Award, Briefcase, Timer
} from 'lucide-react';
import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const TRUST_TIER_COLORS = {
    newbie: 'bg-gray-100 text-gray-800',
    bronze: 'bg-amber-100 text-amber-800',
    silver: 'bg-slate-100 text-slate-800',
    gold: 'bg-yellow-100 text-yellow-800',
    platinum: 'bg-cyan-100 text-cyan-800',
    elite: 'bg-purple-100 text-purple-800',
    diamond: 'bg-blue-100 text-blue-800',
};

const DAYS_MAP = { 1: 'Mon', 2: 'Tue', 3: 'Wed', 4: 'Thu', 5: 'Fri', 6: 'Sat', 7: 'Sun' };
const SOCIAL_LABELS = { instagram: 'Instagram', facebook: 'Facebook', x: 'X (Twitter)', linkedin: 'LinkedIn',
    tiktok: 'TikTok', youtube: 'YouTube', whatsapp: 'WhatsApp' };

export default function BusinessPage() {
    const { slug } = useParams();
    const { user } = useAuth();
    const navigate = useNavigate();
    const [business, setBusiness] = useState(null);
    const [loading, setLoading] = useState(true);
    const [partnerLoading, setPartnerLoading] = useState(false);

    useEffect(() => {
        const fetchBusiness = async () => {
            try {
                const res = await axios.get(`${API}/business/${slug}`);
                setBusiness(res.data);
            } catch (error) {
                if (error.response?.status === 404) {
                    setBusiness(null);
                }
            } finally {
                setLoading(false);
            }
        };
        fetchBusiness();
    }, [slug]);

    const handleCopyLink = () => {
        const url = `${window.location.origin}/biz/${slug}`;
        navigator.clipboard.writeText(url);
        toast.success('Link copied to clipboard');
    };

    const handleShareWhatsApp = () => {
        const url = `${window.location.origin}/biz/${slug}`;
        const text = `Check out ${business?.business_name} on strapQ — ${url}`;
        window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank');
    };

    const handleShareTwitter = () => {
        const url = `${window.location.origin}/biz/${slug}`;
        const text = `Check out ${business?.business_name} on @strapQ`;
        window.open(`https://twitter.com/intent/tweet?text=${encodeURIComponent(text)}&url=${encodeURIComponent(url)}`, '_blank');
    };

    const handlePartnerRequest = async () => {
        if (!user) {
            navigate('/login');
            return;
        }
        setPartnerLoading(true);
        try {
            await axios.post(`${API}/business/${slug}/request-partnership`);
            toast.success('Partnership request sent!');
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to send request');
        } finally {
            setPartnerLoading(false);
        }
    };

    const formatPrice = (price) => `₦${(price || 0).toLocaleString()}`;

    if (loading) {
        return (
            <div className="min-h-screen flex items-center justify-center bg-background">
                <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
            </div>
        );
    }

    if (!business) {
        return (
            <div className="min-h-screen flex items-center justify-center bg-background">
                <div className="text-center">
                    <Building2 className="w-16 h-16 mx-auto mb-4 text-muted-foreground/30" />
                    <h1 className="font-heading font-bold text-2xl mb-2">Business not found</h1>
                    <p className="text-muted-foreground mb-4">This business page doesn't exist or has been removed.</p>
                    <Link to="/">
                        <Button>Back to Home</Button>
                    </Link>
                </div>
            </div>
        );
    }

    return (
        <div className="min-h-screen bg-background">
            {/* Nav */}
            <nav className="sticky top-0 z-50 bg-background/80 backdrop-blur-sm border-b">
                <div className="max-w-5xl mx-auto px-4 py-3 flex items-center justify-between">
                    <Link to="/" className="flex items-center gap-2">
                        <div className="w-8 h-8 bg-primary rounded-sm flex items-center justify-center">
                            <Package className="w-4 h-4 text-primary-foreground" />
                        </div>
                        <span className="font-heading font-bold text-lg">strapQ</span>
                    </Link>
                    <div className="flex items-center gap-2">
                        <Button size="sm" variant="outline" onClick={handleCopyLink}>
                            <Copy className="w-3 h-3 mr-1" /> Copy Link
                        </Button>
                        {user ? (
                            <Link to="/dashboard">
                                <Button size="sm" variant="ghost">Dashboard</Button>
                            </Link>
                        ) : (
                            <Link to="/register">
                                <Button size="sm">Join strapQ</Button>
                            </Link>
                        )}
                    </div>
                </div>
            </nav>

            <div className="max-w-5xl mx-auto px-4 py-8">
                {/* Hero Section */}
                <div className="bg-gradient-to-br from-primary/5 to-primary/10 rounded-2xl p-8 mb-8 border">
                    <div className="flex flex-col md:flex-row gap-6 items-start">
                        {/* Logo/Avatar */}
                        <div className="w-24 h-24 bg-gradient-to-br from-primary to-primary/80 rounded-2xl flex items-center justify-center shadow-lg shrink-0">
                            {business.business_logo_url ? (
                                <img src={business.business_logo_url} alt={business.business_name} className="w-full h-full object-cover rounded-2xl" />
                            ) : (
                                <span className="text-4xl font-bold text-primary-foreground">
                                    {(business.business_name || 'B')[0].toUpperCase()}
                                </span>
                            )}
                        </div>

                        <div className="flex-1">
                            <div className="flex flex-wrap items-center gap-2 mb-2">
                                <h1 className="font-heading font-bold text-3xl">{business.business_name}</h1>
                                {business.verification_status === 'verified' && (
                                    <CheckCircle2 className="w-6 h-6 text-blue-500" />
                                )}
                            </div>

                            <div className="flex flex-wrap items-center gap-2 mb-3">
                                {business.business_type && (
                                    <Badge variant="secondary" className="capitalize">{business.business_type.replace('_', ' ')}</Badge>
                                )}
                                <Badge className={`${TRUST_TIER_COLORS[business.trust_tier] || TRUST_TIER_COLORS.newbie} capitalize`}>
                                    {business.trust_tier} tier
                                </Badge>
                                {business.active_role && (
                                    <Badge variant="outline" className="capitalize">{business.active_role}</Badge>
                                )}
                            </div>

                            {business.rating > 0 && (
                                <div className="flex items-center gap-2 mb-3">
                                    <div className="flex items-center gap-0.5">
                                        {[1,2,3,4,5].map(s => (
                                            <Star key={s} className={`w-4 h-4 ${s <= Math.round(business.rating) ? 'text-yellow-400 fill-yellow-400' : 'text-gray-300'}`} />
                                        ))}
                                    </div>
                                    <span className="text-sm font-medium">{business.rating.toFixed(1)}</span>
                                    <span className="text-sm text-muted-foreground">({business.total_ratings} ratings)</span>
                                </div>
                            )}

                            {business.business_description && (
                                <p className="text-muted-foreground mb-3">{business.business_description}</p>
                            )}

                            {/* Enriched Info Row */}
                            <div className="flex flex-wrap items-center gap-2 mb-3">
                                {business.industry_vertical && (
                                    <Badge variant="outline" className="gap-1">
                                        <Briefcase className="w-3 h-3" />
                                        {business.industry_vertical.replace(/_/g, ' ')}
                                    </Badge>
                                )}
                                {business.employee_count && (
                                    <Badge variant="outline" className="gap-1">
                                        <Users className="w-3 h-3" />
                                        {business.employee_count} employees
                                    </Badge>
                                )}
                                {business.service_level_expectation && (
                                    <Badge variant="outline" className="gap-1">
                                        <Timer className="w-3 h-3" />
                                        {business.service_level_expectation.replace(/_/g, ' ')} SLA
                                    </Badge>
                                )}
                            </div>

                            {/* Certifications */}
                            {business.certifications?.length > 0 && (
                                <div className="flex flex-wrap gap-1.5 mb-3">
                                    {business.certifications.map((cert, i) => (
                                        <Badge key={i} className="bg-emerald-50 text-emerald-700 border-emerald-200 gap-1 text-xs">
                                            <Award className="w-3 h-3" />
                                            {cert}
                                        </Badge>
                                    ))}
                                </div>
                            )}

                            <div className="flex flex-wrap items-center gap-4 text-sm text-muted-foreground">
                                {(business.business_city || business.business_state) && (
                                    <span className="flex items-center gap-1">
                                        <MapPin className="w-4 h-4" />
                                        {[business.business_city, business.business_state].filter(Boolean).join(', ')}
                                    </span>
                                )}
                                {business.business_website && (
                                    <a href={business.business_website} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-primary hover:underline">
                                        <Globe className="w-4 h-4" />
                                        Website
                                        <ExternalLink className="w-3 h-3" />
                                    </a>
                                )}
                                {business.phone && (
                                    <a href={`tel:${business.phone}`} className="flex items-center gap-1 hover:text-foreground transition-colors">
                                        <Phone className="w-4 h-4" />
                                        {business.phone}
                                    </a>
                                )}
                                {business.operating_hours && (
                                    <span className="flex items-center gap-1">
                                        <Clock className="w-4 h-4" />
                                        {business.operating_hours}
                                    </span>
                                )}
                                {business.member_since && (
                                    <span className="flex items-center gap-1">
                                        <Calendar className="w-4 h-4" />
                                        Member since {new Date(business.member_since).getFullYear()}
                                    </span>
                                )}
                            </div>
                            {Object.keys(business.social_links || {}).length > 0 && (
                                <div className="flex flex-wrap gap-2 mt-3" data-testid="business-social-links">
                                    {Object.entries(business.social_links).map(([network, url]) => (
                                        <a key={network} href={url} target="_blank" rel="noopener noreferrer"
                                            className="inline-flex items-center gap-1 px-3 py-1 rounded-full border text-xs font-medium hover:border-primary/50 hover:text-primary transition-colors">
                                            {SOCIAL_LABELS[network] || network}
                                            <ExternalLink className="w-3 h-3" />
                                        </a>
                                    ))}
                                </div>
                            )}
                        </div>
                    </div>
                </div>

                {/* Stats Row */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-8">
                    <div className="bg-background border rounded-xl p-4 text-center">
                        <Package className="w-6 h-6 mx-auto mb-2 text-primary" />
                        <p className="text-2xl font-bold">{business.completed_orders || 0}</p>
                        <p className="text-xs text-muted-foreground">Completed Orders</p>
                    </div>
                    {business.offers_transportation && (
                        <div className="bg-background border rounded-xl p-4 text-center">
                            <Truck className="w-6 h-6 mx-auto mb-2 text-emerald-600" />
                            <p className="text-sm font-semibold">Transportation</p>
                            <p className="text-xs text-muted-foreground">Fleet delivery</p>
                        </div>
                    )}
                    {business.offers_warehousing && (
                        <div className="bg-background border rounded-xl p-4 text-center">
                            <Warehouse className="w-6 h-6 mx-auto mb-2 text-blue-600" />
                            <p className="text-sm font-semibold">Warehousing</p>
                            <p className="text-xs text-muted-foreground">Storage available</p>
                        </div>
                    )}
                    {(business.coverage_states?.length > 0 || business.coverage_zones?.length > 0) && (
                        <div className="bg-background border rounded-xl p-4 text-center">
                            <MapPin className="w-6 h-6 mx-auto mb-2 text-orange-500" />
                            <p className="text-2xl font-bold">
                                {business.coverage_states?.length === 37 ? 'All' : (business.coverage_states?.length || business.coverage_zones.length)}
                            </p>
                            <p className="text-xs text-muted-foreground">
                                {business.coverage_states?.length > 0 ? 'States served' : 'Routes'}
                            </p>
                        </div>
                    )}
                </div>

                {/* Where they deliver */}
                {(business.coverage_states?.length > 0 || business.coverage_zones?.length > 0) && (
                    <div className="mb-8" data-testid="biz-coverage">
                        <h2 className="font-heading font-bold text-xl mb-4 flex items-center gap-2">
                            <MapPin className="w-5 h-5" />
                            Where we deliver
                        </h2>
                        {business.coverage_states?.length > 0 && (
                            <div className="flex flex-wrap gap-2 mb-3">
                                {business.coverage_states.length === 37 ? (
                                    <Badge className="text-sm px-3 py-1">Nationwide · all 36 states + FCT</Badge>
                                ) : business.coverage_states.map(s => (
                                    <Badge key={s} variant="secondary" className="text-sm px-3 py-1 rounded-full">{s}</Badge>
                                ))}
                            </div>
                        )}
                        {business.coverage_zones?.length > 0 && (
                            <div className="space-y-2">
                                {business.coverage_zones.map((z, i) => (
                                    <div key={i} className="flex items-center gap-2 text-sm text-muted-foreground">
                                        <span>{(z.origin_cities || z.origin || []).join(', ')}</span>
                                        <ArrowRight className="w-3 h-3" />
                                        <span>{(z.destination_cities || z.destination || []).join(', ')}</span>
                                    </div>
                                ))}
                            </div>
                        )}
                    </div>
                )}

                {/* Assets Breakdown */}
                {business.assets_summary && Object.keys(business.assets_summary).length > 0 && (
                    <div className="mb-8">
                        <h2 className="font-heading font-bold text-xl mb-4 flex items-center gap-2">
                            <Truck className="w-5 h-5" />
                            Fleet & Assets
                        </h2>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                            {Object.entries(business.assets_summary).map(([type, count]) => (
                                <div key={type} className="bg-background border rounded-xl p-4 text-center">
                                    <p className="text-2xl font-bold">{count}</p>
                                    <p className="text-xs text-muted-foreground capitalize">{type.replace(/_/g, ' ')}s</p>
                                </div>
                            ))}
                        </div>
                    </div>
                )}

                {/* Active Schedules */}
                {business.schedules?.length > 0 && (
                    <div className="mb-8">
                        <h2 className="font-heading font-bold text-xl mb-4 flex items-center gap-2">
                            <Calendar className="w-5 h-5" />
                            Delivery Schedules
                        </h2>
                        <div className="space-y-3">
                            {business.schedules.map((s) => (
                                <div key={s.id} className="bg-background border rounded-xl p-4 hover:shadow-md transition-shadow">
                                    <div className="flex justify-between items-start">
                                        <div>
                                            <h3 className="font-semibold">{s.route_name}</h3>
                                            <div className="flex items-center gap-2 text-sm text-muted-foreground mt-1">
                                                <MapPin className="w-3 h-3 text-green-500" />
                                                {s.origin_city}
                                                <ArrowRight className="w-3 h-3" />
                                                <MapPin className="w-3 h-3 text-red-500" />
                                                {s.destination_city}
                                            </div>
                                            <div className="flex items-center gap-3 mt-2 text-sm">
                                                <span className="flex items-center gap-1">
                                                    <Clock className="w-3 h-3" />
                                                    {s.departure_time}
                                                </span>
                                                {s.days_of_week?.length > 0 && (
                                                    <span>{s.days_of_week.map(d => DAYS_MAP[d]).join(', ')}</span>
                                                )}
                                                {s.vehicle_type && <Badge variant="outline" className="text-xs">{s.vehicle_type}</Badge>}
                                            </div>
                                            {s.next_departure && (
                                                <p className="text-xs text-emerald-700 mt-1.5 font-medium">
                                                    Next departure: {new Date(`${s.next_departure}T00:00:00`).toLocaleDateString('en-NG', { weekday: 'short', day: 'numeric', month: 'short' })}
                                                </p>
                                            )}
                                        </div>
                                        <div className="text-right">
                                            <p className="font-bold text-lg text-primary">{formatPrice(s.price_per_slot)}</p>
                                            <p className="text-xs text-muted-foreground">per slot • {s.total_slots} total</p>
                                            <Link to="/schedules">
                                                <Button size="sm" className="mt-2">
                                                    Book <ArrowRight className="w-3 h-3 ml-1" />
                                                </Button>
                                            </Link>
                                        </div>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>
                )}

                {/* Actions */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8">
                    <Link to={user ? '/orders/new' : '/register'}>
                        <Button variant="outline" className="w-full h-14 text-left justify-start gap-3">
                            <Package className="w-5 h-5 text-primary" />
                            <div>
                                <p className="font-semibold text-sm">Send a Delivery</p>
                                <p className="text-xs text-muted-foreground">Create an order</p>
                            </div>
                        </Button>
                    </Link>
                    <Button
                        variant="outline"
                        className="w-full h-14 text-left justify-start gap-3"
                        onClick={handlePartnerRequest}
                        disabled={partnerLoading}
                    >
                        <Handshake className="w-5 h-5 text-emerald-600" />
                        <div>
                            <p className="font-semibold text-sm">Request Partnership</p>
                            <p className="text-xs text-muted-foreground">Connect businesses</p>
                        </div>
                    </Button>
                    {business.schedules?.length > 0 && (
                        <Link to="/schedules">
                            <Button variant="outline" className="w-full h-14 text-left justify-start gap-3">
                                <Calendar className="w-5 h-5 text-violet-600" />
                                <div>
                                    <p className="font-semibold text-sm">View Schedules</p>
                                    <p className="text-xs text-muted-foreground">Book delivery slots</p>
                                </div>
                            </Button>
                        </Link>
                    )}
                </div>

                {/* Share Bar */}
                <div className="bg-muted/50 rounded-xl p-4 border flex flex-col sm:flex-row items-center justify-between gap-4">
                    <p className="text-sm font-medium">Share this business page:</p>
                    <div className="flex items-center gap-2">
                        <Button size="sm" variant="outline" onClick={handleCopyLink}>
                            <Copy className="w-3 h-3 mr-1.5" />
                            Copy Link
                        </Button>
                        <Button size="sm" variant="outline" onClick={handleShareWhatsApp} className="text-green-600 hover:text-green-700">
                            💬 WhatsApp
                        </Button>
                        <Button size="sm" variant="outline" onClick={handleShareTwitter}>
                            🐦 Twitter / X
                        </Button>
                    </div>
                </div>
            </div>
        </div>
    );
}
