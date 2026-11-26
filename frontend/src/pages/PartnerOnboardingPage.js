import { useState, useEffect, useCallback } from 'react';
import { useNavigate, useSearchParams, Link } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Switch } from '@/components/ui/switch';
import { 
    Building2,
    MapPin,
    DollarSign,
    CheckCircle2,
    ArrowRight,
    ArrowLeft,
    Loader2,
    Plus,
    X,
    Truck,
    Calculator,
    FileCheck,
    Settings2,
    Star,
    ShieldCheck,
    Sparkles,
    ChevronDown,
    Search
} from 'lucide-react';
import { toast } from 'sonner';
import { NIGERIAN_STATES, INTRASTATE_KEY, INTERSTATE_KEY } from '@/lib/nigeria';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Nigerian cities for selection
const NIGERIAN_CITIES = [
    'Lagos', 'Ikeja', 'Lekki', 'Victoria Island', 'Ikoyi', 'Surulere', 'Yaba', 'Agege',
    'Abuja', 'Wuse', 'Garki', 'Maitama', 'Asokoro',
    'Port Harcourt', 'Kano', 'Ibadan', 'Kaduna', 'Benin City', 'Enugu', 'Onitsha',
    'Warri', 'Calabar', 'Owerri', 'Uyo', 'Jos', 'Ilorin', 'Abeokuta', 'Aba'
].sort();

const STEPS = [
    { id: 1, title: 'Business Details', icon: Building2 },
    { id: 2, title: 'Coverage', icon: MapPin },
    { id: 3, title: 'Pricing Model', icon: DollarSign },
    { id: 4, title: 'Review & Submit', icon: FileCheck }
];

// Zones saved by older clients/seeds may use origin/destination keys
const normaliseZone = (z) => ({
    origin_cities: z.origin_cities || z.origin || [],
    destination_cities: z.destination_cities || z.destination || [],
});

export default function PartnerOnboardingPage() {
    const { user } = useAuth();
    const navigate = useNavigate();
    const [searchParams] = useSearchParams();
    const welcome = searchParams.get('welcome') === '1';
    const [currentStep, setCurrentStep] = useState(1);
    const [submitting, setSubmitting] = useState(false);
    const [loading, setLoading] = useState(true);
    const [listing, setListing] = useState(null);   // existing listing → edit mode
    const isEdit = !!listing;
    
    // Form state (prefilled from the business profile)
    const [formData, setFormData] = useState({
        business_name: user?.business_name || '',
        description: user?.business_description || '',
        coverage_states: NIGERIAN_STATES.includes(user?.state) ? [user.state] : [],
        coverage_zones: [],
        pricing_model: 'static',
        static_rates: {},
        base_drop_fee: 1000,
        price_per_km: 100,
        price_per_slot: 50
    });

    // Coverage zone builder state
    const [newZone, setNewZone] = useState({
        origin_cities: [],
        destination_cities: []
    });
    const [stateQuery, setStateQuery] = useState('');
    const [showRoutes, setShowRoutes] = useState(false);
    const hasCoverage = formData.coverage_states.length > 0 || formData.coverage_zones.length > 0;

    const applyListing = useCallback((data) => {
        setListing(data);
        setFormData({
            business_name: data.business_name || '',
            description: data.description || '',
            coverage_states: data.coverage_states || [],
            coverage_zones: (data.coverage_zones || []).map(normaliseZone),
            pricing_model: data.pricing_model || 'static',
            static_rates: data.static_rates || {},
            base_drop_fee: data.base_drop_fee ?? 0,
            price_per_km: data.price_per_km ?? 0,
            price_per_slot: data.price_per_slot ?? 0,
        });
        setShowRoutes((data.coverage_zones || []).length > 0);
    }, []);

    const loadListing = useCallback(async (partnerId) => {
        try {
            const { data } = await axios.get(`${API}/logistics-partners/me`, {
                params: partnerId ? { partner_id: partnerId } : undefined,
            });
            applyListing(data);
        } catch (error) {
            if (error.response?.status !== 404) {
                toast.error('Could not load your carrier listing');
            } else if (welcome && user?.business_name) {
                // Name/description come from sign-up — jump to what's missing
                setCurrentStep(2);
            }
        } finally {
            setLoading(false);
        }
    }, [applyListing, welcome, user?.business_name]);

    useEffect(() => { loadListing(); }, [loadListing]);

    const handleNext = () => {
        if (currentStep === 1 && !formData.business_name) {
            toast.error('Please enter your business name');
            return;
        }
        if (currentStep === 2 && !hasCoverage) {
            toast.error('Pick at least one state you deliver in');
            return;
        }
        setCurrentStep(prev => Math.min(prev + 1, 4));
    };

    const handleBack = () => {
        setCurrentStep(prev => Math.max(prev - 1, 1));
    };

    const addCoverageZone = () => {
        if (newZone.origin_cities.length === 0 || newZone.destination_cities.length === 0) {
            toast.error('Please select at least one origin and destination city');
            return;
        }
        setFormData(prev => ({
            ...prev,
            coverage_zones: [...prev.coverage_zones, { ...newZone }]
        }));
        setNewZone({ origin_cities: [], destination_cities: [] });
        toast.success('Route added');
    };

    const removeCoverageZone = (index) => {
        setFormData(prev => ({
            ...prev,
            coverage_zones: prev.coverage_zones.filter((_, i) => i !== index)
        }));
    };

    const toggleState = (state) => {
        setFormData(prev => ({
            ...prev,
            coverage_states: prev.coverage_states.includes(state)
                ? prev.coverage_states.filter(s => s !== state)
                : [...prev.coverage_states, state].sort(),
        }));
    };

    const setAllStates = (on) => {
        setFormData(prev => ({ ...prev, coverage_states: on ? [...NIGERIAN_STATES] : [] }));
    };

    const toggleCity = (type, city) => {
        setNewZone(prev => {
            const cities = prev[type];
            if (cities.includes(city)) {
                return { ...prev, [type]: cities.filter(c => c !== city) };
            } else {
                return { ...prev, [type]: [...cities, city] };
            }
        });
    };

    const updateStaticRate = (origin, destination, rate) => {
        const key = destination ? `${origin}->${destination}` : origin;
        setFormData(prev => ({
            ...prev,
            static_rates: { ...prev.static_rates, [key]: parseFloat(rate) || 0 }
        }));
    };

    // Only keep flat rates for routes that are still covered (+ state-level rates)
    const buildPayload = () => {
        const routes = new Set(formData.coverage_zones.flatMap(z =>
            z.origin_cities.flatMap(o => z.destination_cities.map(d => `${o}->${d}`))
        ));
        routes.add(INTRASTATE_KEY);
        routes.add(INTERSTATE_KEY);
        const static_rates = Object.fromEntries(
            Object.entries(formData.static_rates).filter(([k, v]) => routes.has(k) && v > 0)
        );
        return { ...formData, static_rates };
    };

    const handleSubmit = async () => {
        if (!formData.business_name || !hasCoverage) {
            toast.error('Add your business name and at least one state you deliver in');
            return;
        }
        setSubmitting(true);
        try {
            if (isEdit) {
                const { data } = await axios.put(`${API}/logistics-partners/me`, buildPayload(), {
                    params: { partner_id: listing.id },
                });
                applyListing({ ...listing, ...data });
                toast.success('Carrier listing updated');
            } else {
                await axios.post(`${API}/logistics-partners`, buildPayload());
                toast.success("You're listed! Merchants can now book your fleet.");
                if (welcome) {
                    navigate('/verification');
                    return;
                }
                await loadListing();
                setCurrentStep(1);
            }
        } catch (error) {
            if (error.response?.status === 409) {
                toast.info('You already have a listing — opening it for editing');
                await loadListing();
            } else {
                toast.error(error.response?.data?.detail || 'Failed to save. Please try again.');
            }
        } finally {
            setSubmitting(false);
        }
    };

    const toggleActive = async (checked) => {
        try {
            const { data } = await axios.put(`${API}/logistics-partners/me`, { is_active: checked }, {
                params: { partner_id: listing.id },
            });
            setListing(prev => ({ ...prev, ...data }));
            toast.success(checked ? 'Listing is live — merchants can find you' : 'Listing paused — hidden from merchants');
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Could not update listing');
        }
    };

    if (loading) {
        return (
            <DashboardLayout>
                <div className="flex items-center justify-center py-24">
                    <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />
                </div>
            </DashboardLayout>
        );
    }

    return (
        <DashboardLayout>
            <div className="max-w-3xl mx-auto space-y-6">
                {/* Header */}
                {isEdit ? (
                    <Card className="rounded-xl overflow-hidden border-emerald-200 dark:border-emerald-900">
                        <div className="h-1.5 bg-gradient-to-r from-emerald-500 via-teal-500 to-blue-500" />
                        <CardContent className="p-5 flex flex-col sm:flex-row sm:items-center gap-4">
                            <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center shrink-0">
                                <Truck className="w-6 h-6 text-white" />
                            </div>
                            <div className="flex-1 min-w-0">
                                <div className="flex items-center gap-2 flex-wrap">
                                    <h1 className="font-heading font-bold text-xl sm:text-2xl truncate" data-testid="partner-onboarding-title">
                                        Carrier Listing
                                    </h1>
                                    <Badge className={listing.is_active ? 'bg-emerald-100 text-emerald-700 hover:bg-emerald-100' : 'bg-amber-100 text-amber-700 hover:bg-amber-100'}>
                                        {listing.is_active ? 'Live' : 'Paused'}
                                    </Badge>
                                    {listing.is_verified && (
                                        <Badge variant="outline" className="gap-1"><ShieldCheck className="w-3 h-3" /> Verified</Badge>
                                    )}
                                </div>
                                <p className="text-sm text-muted-foreground mt-0.5">
                                    What merchants see when they pick a logistics company.
                                    <span className="inline-flex items-center gap-1 ml-2">
                                        <Star className="w-3 h-3 text-amber-500 fill-amber-500" />{Number(listing.rating || 0).toFixed(1)}
                                        <span className="mx-1">·</span>{listing.completed_jobs || 0} jobs
                                    </span>
                                </p>
                                {listing.listings?.length > 1 && (
                                    <select
                                        value={listing.id}
                                        onChange={(e) => { setLoading(true); loadListing(e.target.value); }}
                                        className="mt-2 h-8 rounded-md border border-input bg-background px-2 text-xs"
                                        data-testid="listing-switcher"
                                    >
                                        {listing.listings.map(l => <option key={l.id} value={l.id}>{l.business_name}</option>)}
                                    </select>
                                )}
                            </div>
                            <div className="flex sm:flex-col items-center sm:items-end gap-3">
                                <label className="flex items-center gap-2 text-sm cursor-pointer">
                                    <Switch checked={!!listing.is_active} onCheckedChange={toggleActive} data-testid="listing-active-switch" />
                                    {listing.is_active ? 'Accepting jobs' : 'Hidden'}
                                </label>
                                <Button asChild variant="outline" size="sm" className="rounded-sm">
                                    <Link to="/fleet" data-testid="listing-dispatch-link">
                                        <Settings2 className="w-4 h-4 mr-1.5" /> Dispatch settings
                                    </Link>
                                </Button>
                            </div>
                        </CardContent>
                    </Card>
                ) : (
                    <div className="text-center">
                        {welcome && (
                            <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300 px-3 py-1 text-xs font-medium mb-3">
                                <Sparkles className="w-3.5 h-3.5" /> Welcome to strapQ — 2 minutes to get bookable
                            </div>
                        )}
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="partner-onboarding-title">
                            {welcome ? 'List your fleet' : 'Create your Carrier Listing'}
                        </h1>
                        <p className="text-muted-foreground mt-2">
                            Tell merchants where you deliver and how you charge — they&apos;ll book you straight from New Order.
                        </p>
                        {welcome && (
                            <button
                                type="button"
                                onClick={() => navigate('/verification')}
                                className="text-sm text-muted-foreground hover:text-foreground underline underline-offset-4 mt-2"
                                data-testid="listing-skip-btn"
                            >
                                Skip for now
                            </button>
                        )}
                    </div>
                )}

                {/* Progress Steps (free navigation once a listing exists) */}
                <div className="flex items-center justify-center gap-2">
                    {STEPS.map((step, index) => {
                        const title = isEdit && step.id === 4 ? 'Review & Save' : step.title;
                        return (
                            <div key={step.id} className="flex items-center">
                                <button
                                    type="button"
                                    disabled={!isEdit && step.id > currentStep}
                                    onClick={() => setCurrentStep(step.id)}
                                    className={`flex items-center gap-2 px-3 py-2 rounded-sm transition-colors disabled:cursor-default ${
                                        currentStep === step.id 
                                            ? 'bg-primary text-primary-foreground' 
                                            : currentStep > step.id || isEdit
                                                ? 'bg-green-100 text-green-700 hover:bg-green-200'
                                                : 'bg-muted text-muted-foreground'
                                    }`}
                                    data-testid={`listing-step-${step.id}`}
                                >
                                    {currentStep > step.id || (isEdit && currentStep !== step.id) ? (
                                        <CheckCircle2 className="w-4 h-4" />
                                    ) : (
                                        <step.icon className="w-4 h-4" />
                                    )}
                                    <span className="hidden sm:inline text-sm font-medium">{title}</span>
                                </button>
                                {index < STEPS.length - 1 && (
                                    <div className={`w-8 h-0.5 mx-1 ${currentStep > step.id ? 'bg-green-500' : 'bg-muted'}`} />
                                )}
                            </div>
                        );
                    })}
                </div>

                {/* Step Content */}
                <Card className="rounded-sm">
                    <CardContent className="p-6">
                        {/* Step 1: Business Details */}
                        {currentStep === 1 && (
                            <div className="space-y-6" data-testid="step-business-details">
                                <div className="text-center mb-6">
                                    <Building2 className="w-12 h-12 text-primary mx-auto mb-3" />
                                    <h2 className="font-heading font-bold text-xl">Business Details</h2>
                                    <p className="text-sm text-muted-foreground">Tell us about your logistics business</p>
                                </div>

                                <div className="space-y-4">
                                    <div className="space-y-2">
                                        <Label htmlFor="business_name">Business Name *</Label>
                                        <Input
                                            id="business_name"
                                            placeholder="e.g., FastTrack Logistics"
                                            value={formData.business_name}
                                            onChange={(e) => setFormData({ ...formData, business_name: e.target.value })}
                                            className="rounded-sm"
                                            data-testid="business-name-input"
                                        />
                                    </div>

                                    <div className="space-y-2">
                                        <Label htmlFor="description">Business Description</Label>
                                        <Textarea
                                            id="description"
                                            placeholder="Describe your logistics services, fleet size, specializations..."
                                            value={formData.description}
                                            onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                                            className="rounded-sm min-h-[100px]"
                                            data-testid="business-description-input"
                                        />
                                    </div>
                                </div>
                            </div>
                        )}

                        {/* Step 2: Coverage Zones */}
                        {currentStep === 2 && (
                            <div className="space-y-6" data-testid="step-coverage-zones">
                                <div className="text-center mb-6">
                                    <MapPin className="w-12 h-12 text-primary mx-auto mb-3" />
                                    <h2 className="font-heading font-bold text-xl">Where do you deliver?</h2>
                                    <p className="text-sm text-muted-foreground">Tick the states you pick up from and deliver to. Merchants in these states can book you.</p>
                                </div>

                                {/* States (primary) */}
                                <div className="space-y-3" data-testid="coverage-states">
                                    <div className="flex items-center justify-between gap-3">
                                        <Label>
                                            States you deliver to
                                            <span className="ml-2 text-xs font-normal text-muted-foreground">
                                                {formData.coverage_states.length} selected
                                            </span>
                                        </Label>
                                        <button
                                            type="button"
                                            className="text-xs font-medium text-primary hover:underline"
                                            onClick={() => setAllStates(formData.coverage_states.length !== NIGERIAN_STATES.length)}
                                            data-testid="states-select-all"
                                        >
                                            {formData.coverage_states.length === NIGERIAN_STATES.length ? 'Clear all' : 'Nationwide'}
                                        </button>
                                    </div>
                                    <div className="relative">
                                        <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                                        <Input
                                            value={stateQuery}
                                            onChange={(e) => setStateQuery(e.target.value)}
                                            placeholder="Search states"
                                            className="pl-9 rounded-sm h-9"
                                            data-testid="states-search"
                                        />
                                    </div>
                                    <div className="flex flex-wrap gap-2 max-h-56 overflow-y-auto p-1">
                                        {NIGERIAN_STATES
                                            .filter(s => s.toLowerCase().includes(stateQuery.trim().toLowerCase()))
                                            .map(state => {
                                                const on = formData.coverage_states.includes(state);
                                                return (
                                                    <button
                                                        key={state}
                                                        type="button"
                                                        onClick={() => toggleState(state)}
                                                        aria-pressed={on}
                                                        data-testid={`state-chip-${state.replace(/\s+/g, '-').toLowerCase()}`}
                                                        className={`px-3 py-1.5 rounded-full text-sm border transition-all duration-150 active:scale-95 ${
                                                            on
                                                                ? 'bg-primary text-primary-foreground border-primary shadow-sm'
                                                                : 'bg-background hover:border-primary/60 hover:bg-primary/5'
                                                        }`}
                                                    >
                                                        {on && <CheckCircle2 className="w-3.5 h-3.5 inline mr-1 -mt-0.5" />}
                                                        {state}
                                                    </button>
                                                );
                                            })}
                                    </div>
                                </div>

                                {/* Specific routes (optional) */}
                                <div className="border rounded-sm">
                                    <button
                                        type="button"
                                        onClick={() => setShowRoutes(v => !v)}
                                        className="w-full flex items-center justify-between p-3 text-left hover:bg-secondary/60 transition-colors"
                                        data-testid="toggle-specific-routes"
                                    >
                                        <span>
                                            <span className="font-medium text-sm">Specific city routes</span>
                                            <span className="ml-2 text-xs text-muted-foreground">
                                                Optional{formData.coverage_zones.length > 0 ? ` · ${formData.coverage_zones.length} added` : ' · e.g. Lagos → Abuja only'}
                                            </span>
                                        </span>
                                        <ChevronDown className={`w-4 h-4 transition-transform ${showRoutes ? 'rotate-180' : ''}`} />
                                    </button>
                                    {showRoutes && (
                                <div className="p-4 pt-0 space-y-4">
                                <p className="text-xs text-muted-foreground">
                                    Routes always count, even into states you didn't tick — handy for one-off long-haul lanes.
                                </p>

                                {/* Existing Zones */}
                                {formData.coverage_zones.length > 0 && (
                                    <div className="space-y-3">
                                        <Label>Your routes</Label>
                                        {formData.coverage_zones.map((zone, index) => (
                                            <div key={index} className="flex items-center justify-between p-3 bg-secondary rounded-sm">
                                                <div className="flex items-center gap-2">
                                                    <Badge variant="outline">{zone.origin_cities.join(', ')}</Badge>
                                                    <ArrowRight className="w-4 h-4 text-muted-foreground" />
                                                    <Badge variant="outline">{zone.destination_cities.join(', ')}</Badge>
                                                </div>
                                                <Button 
                                                    variant="ghost" 
                                                    size="icon"
                                                    className="h-8 w-8 text-red-600"
                                                    onClick={() => removeCoverageZone(index)}
                                                >
                                                    <X className="w-4 h-4" />
                                                </Button>
                                            </div>
                                        ))}
                                    </div>
                                )}

                                {/* Add New Zone */}
                                <div className="border rounded-sm p-4 space-y-4">
                                    <h3 className="font-medium">Add a route</h3>
                                    
                                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                        <div className="space-y-2">
                                            <Label>Pickup Cities (Origin)</Label>
                                            <div className="max-h-40 overflow-y-auto border rounded-sm p-2 space-y-1">
                                                {NIGERIAN_CITIES.map(city => (
                                                    <label 
                                                        key={city} 
                                                        className={`flex items-center gap-2 p-1.5 rounded cursor-pointer hover:bg-secondary ${
                                                            newZone.origin_cities.includes(city) ? 'bg-primary/10' : ''
                                                        }`}
                                                    >
                                                        <input
                                                            type="checkbox"
                                                            checked={newZone.origin_cities.includes(city)}
                                                            onChange={() => toggleCity('origin_cities', city)}
                                                            className="rounded"
                                                        />
                                                        <span className="text-sm">{city}</span>
                                                    </label>
                                                ))}
                                            </div>
                                            {newZone.origin_cities.length > 0 && (
                                                <div className="flex flex-wrap gap-1 mt-2">
                                                    {newZone.origin_cities.map(city => (
                                                        <Badge key={city} variant="secondary" className="text-xs">
                                                            {city}
                                                        </Badge>
                                                    ))}
                                                </div>
                                            )}
                                        </div>

                                        <div className="space-y-2">
                                            <Label>Delivery Cities (Destination)</Label>
                                            <div className="max-h-40 overflow-y-auto border rounded-sm p-2 space-y-1">
                                                {NIGERIAN_CITIES.map(city => (
                                                    <label 
                                                        key={city} 
                                                        className={`flex items-center gap-2 p-1.5 rounded cursor-pointer hover:bg-secondary ${
                                                            newZone.destination_cities.includes(city) ? 'bg-primary/10' : ''
                                                        }`}
                                                    >
                                                        <input
                                                            type="checkbox"
                                                            checked={newZone.destination_cities.includes(city)}
                                                            onChange={() => toggleCity('destination_cities', city)}
                                                            className="rounded"
                                                        />
                                                        <span className="text-sm">{city}</span>
                                                    </label>
                                                ))}
                                            </div>
                                            {newZone.destination_cities.length > 0 && (
                                                <div className="flex flex-wrap gap-1 mt-2">
                                                    {newZone.destination_cities.map(city => (
                                                        <Badge key={city} variant="secondary" className="text-xs">
                                                            {city}
                                                        </Badge>
                                                    ))}
                                                </div>
                                            )}
                                        </div>
                                    </div>

                                    <Button 
                                        type="button" 
                                        variant="outline" 
                                        className="w-full rounded-sm"
                                        onClick={addCoverageZone}
                                        data-testid="add-zone-btn"
                                    >
                                        <Plus className="w-4 h-4 mr-2" />
                                        Add route
                                    </Button>
                                </div>
                                </div>
                                    )}
                                </div>
                            </div>
                        )}

                        {/* Step 3: Pricing Model */}
                        {currentStep === 3 && (
                            <div className="space-y-6" data-testid="step-pricing-model">
                                <div className="text-center mb-6">
                                    <DollarSign className="w-12 h-12 text-primary mx-auto mb-3" />
                                    <h2 className="font-heading font-bold text-xl">Pricing Model</h2>
                                    <p className="text-sm text-muted-foreground">Choose how you want to charge for deliveries</p>
                                </div>

                                <RadioGroup
                                    value={formData.pricing_model}
                                    onValueChange={(value) => setFormData({ ...formData, pricing_model: value })}
                                    className="space-y-4"
                                >
                                    <label 
                                        className={`flex items-start gap-4 p-4 border rounded-sm cursor-pointer transition-colors ${
                                            formData.pricing_model === 'static' ? 'border-primary bg-primary/5' : 'hover:bg-secondary'
                                        }`}
                                    >
                                        <RadioGroupItem value="static" id="static" className="mt-1" />
                                        <div className="flex-1">
                                            <div className="font-medium">Static Flat Rate</div>
                                            <p className="text-sm text-muted-foreground mt-1">
                                                Fixed prices — one for same-state trips, one for interstate, plus any route overrides
                                            </p>
                                        </div>
                                    </label>

                                    <label 
                                        className={`flex items-start gap-4 p-4 border rounded-sm cursor-pointer transition-colors ${
                                            formData.pricing_model === 'dynamic' ? 'border-primary bg-primary/5' : 'hover:bg-secondary'
                                        }`}
                                    >
                                        <RadioGroupItem value="dynamic" id="dynamic" className="mt-1" />
                                        <div className="flex-1">
                                            <div className="font-medium">Dynamic Pricing</div>
                                            <p className="text-sm text-muted-foreground mt-1">
                                                Calculate price based on distance and cargo size
                                            </p>
                                        </div>
                                    </label>
                                </RadioGroup>

                                {/* Static Pricing Configuration */}
                                {formData.pricing_model === 'static' && (
                                    <div className="space-y-3 pt-4 border-t" data-testid="state-rates">
                                        <Label>Flat rates</Label>
                                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                            {[
                                                { key: INTRASTATE_KEY, label: 'Within the same state', hint: 'e.g. Ikeja → Lekki' },
                                                { key: INTERSTATE_KEY, label: 'Between states', hint: 'e.g. Lagos → Oyo' },
                                            ].map(r => (
                                                <div key={r.key} className="p-3 border rounded-sm space-y-1.5">
                                                    <div className="text-sm font-medium">{r.label}</div>
                                                    <div className="flex items-center gap-1">
                                                        <span className="text-muted-foreground">₦</span>
                                                        <Input
                                                            type="number"
                                                            placeholder="2000"
                                                            value={formData.static_rates[r.key] || ''}
                                                            onChange={(e) => updateStaticRate(r.key, null, e.target.value)}
                                                            className="rounded-sm h-8"
                                                            data-testid={`rate${r.key}`}
                                                        />
                                                    </div>
                                                    <p className="text-xs text-muted-foreground">{r.hint}</p>
                                                </div>
                                            ))}
                                        </div>
                                    </div>
                                )}
                                {formData.pricing_model === 'static' && formData.coverage_zones.length > 0 && (
                                    <div className="space-y-4 pt-4 border-t">
                                        <Label>Route rates <span className="text-xs font-normal text-muted-foreground">(override the flat rates)</span></Label>
                                        <div className="space-y-3">
                                            {formData.coverage_zones.map((zone, zoneIndex) => (
                                                zone.origin_cities.flatMap(origin =>
                                                    zone.destination_cities.map(dest => {
                                                        const key = `${origin}->${dest}`;
                                                        return (
                                                            <div key={key} className="flex items-center gap-3">
                                                                <div className="flex-1 flex items-center gap-2 text-sm">
                                                                    <span>{origin}</span>
                                                                    <ArrowRight className="w-4 h-4 text-muted-foreground" />
                                                                    <span>{dest}</span>
                                                                </div>
                                                                <div className="w-32 flex items-center gap-1">
                                                                    <span className="text-muted-foreground">₦</span>
                                                                    <Input
                                                                        type="number"
                                                                        placeholder="2000"
                                                                        value={formData.static_rates[key] || ''}
                                                                        onChange={(e) => updateStaticRate(origin, dest, e.target.value)}
                                                                        className="rounded-sm h-8"
                                                                    />
                                                                </div>
                                                            </div>
                                                        );
                                                    })
                                                )
                                            ))}
                                        </div>
                                    </div>
                                )}

                                {/* Dynamic Pricing Configuration */}
                                {formData.pricing_model === 'dynamic' && (
                                    <div className="space-y-4 pt-4 border-t">
                                        <Label>Dynamic Pricing Parameters</Label>
                                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                                            <div className="space-y-2">
                                                <Label className="text-xs text-muted-foreground">Base Drop Fee (₦)</Label>
                                                <Input
                                                    type="number"
                                                    value={formData.base_drop_fee}
                                                    onChange={(e) => setFormData({ ...formData, base_drop_fee: parseFloat(e.target.value) || 0 })}
                                                    className="rounded-sm"
                                                    data-testid="base-fee-input"
                                                />
                                            </div>
                                            <div className="space-y-2">
                                                <Label className="text-xs text-muted-foreground">Per Kilometer (₦)</Label>
                                                <Input
                                                    type="number"
                                                    value={formData.price_per_km}
                                                    onChange={(e) => setFormData({ ...formData, price_per_km: parseFloat(e.target.value) || 0 })}
                                                    className="rounded-sm"
                                                    data-testid="price-per-km-input"
                                                />
                                            </div>
                                            <div className="space-y-2">
                                                <Label className="text-xs text-muted-foreground">Per Slot (₦)</Label>
                                                <Input
                                                    type="number"
                                                    value={formData.price_per_slot}
                                                    onChange={(e) => setFormData({ ...formData, price_per_slot: parseFloat(e.target.value) || 0 })}
                                                    className="rounded-sm"
                                                    data-testid="price-per-slot-input"
                                                />
                                            </div>
                                        </div>
                                        <div className="p-3 bg-secondary rounded-sm">
                                            <div className="flex items-center gap-2 mb-2">
                                                <Calculator className="w-4 h-4 text-muted-foreground" />
                                                <span className="text-sm font-medium">Example Calculation</span>
                                            </div>
                                            <p className="text-xs text-muted-foreground">
                                                10km delivery with 5 slots = ₦{formData.base_drop_fee} + (10 × ₦{formData.price_per_km}) + (5 × ₦{formData.price_per_slot}) = 
                                                <span className="font-bold text-foreground ml-1">
                                                    ₦{(formData.base_drop_fee + (10 * formData.price_per_km) + (5 * formData.price_per_slot)).toLocaleString()}
                                                </span>
                                            </p>
                                        </div>
                                    </div>
                                )}
                            </div>
                        )}

                        {/* Step 4: Review & Submit */}
                        {currentStep === 4 && (
                            <div className="space-y-6" data-testid="step-review">
                                <div className="text-center mb-6">
                                    <FileCheck className="w-12 h-12 text-primary mx-auto mb-3" />
                                    <h2 className="font-heading font-bold text-xl">Review & Submit</h2>
                                    <p className="text-sm text-muted-foreground">Confirm your registration details</p>
                                </div>

                                <div className="space-y-4">
                                    {/* Business Details */}
                                    <div className="p-4 border rounded-sm">
                                        <div className="flex items-center gap-2 mb-3">
                                            <Building2 className="w-4 h-4 text-primary" />
                                            <h3 className="font-medium">Business Details</h3>
                                        </div>
                                        <div className="space-y-2 text-sm">
                                            <div className="flex justify-between">
                                                <span className="text-muted-foreground">Business Name</span>
                                                <span className="font-medium">{formData.business_name}</span>
                                            </div>
                                            {formData.description && (
                                                <div>
                                                    <span className="text-muted-foreground">Description</span>
                                                    <p className="mt-1">{formData.description}</p>
                                                </div>
                                            )}
                                        </div>
                                    </div>

                                    {/* Coverage Zones */}
                                    <div className="p-4 border rounded-sm">
                                        <div className="flex items-center gap-2 mb-3">
                                            <MapPin className="w-4 h-4 text-primary" />
                                            <h3 className="font-medium">Coverage</h3>
                                        </div>
                                        <div className="space-y-3">
                                            <div className="flex flex-wrap gap-1.5">
                                                {formData.coverage_states.length === NIGERIAN_STATES.length ? (
                                                    <Badge>Nationwide</Badge>
                                                ) : formData.coverage_states.length > 0 ? (
                                                    formData.coverage_states.map(s => <Badge key={s} variant="secondary">{s}</Badge>)
                                                ) : (
                                                    <span className="text-sm text-muted-foreground">No states — specific routes only</span>
                                                )}
                                            </div>
                                            {formData.coverage_zones.map((zone, index) => (
                                                <div key={index} className="flex items-center gap-2 text-sm">
                                                    <Badge variant="outline">{zone.origin_cities.join(', ')}</Badge>
                                                    <ArrowRight className="w-4 h-4 text-muted-foreground" />
                                                    <Badge variant="outline">{zone.destination_cities.join(', ')}</Badge>
                                                </div>
                                            ))}
                                        </div>
                                    </div>

                                    {/* Pricing Model */}
                                    <div className="p-4 border rounded-sm">
                                        <div className="flex items-center gap-2 mb-3">
                                            <DollarSign className="w-4 h-4 text-primary" />
                                            <h3 className="font-medium">Pricing Model</h3>
                                        </div>
                                        <div className="text-sm">
                                            <Badge variant={formData.pricing_model === 'static' ? 'default' : 'secondary'}>
                                                {formData.pricing_model === 'static' ? 'Static Flat Rate' : 'Dynamic Pricing'}
                                            </Badge>
                                            {formData.pricing_model === 'dynamic' && (
                                                <div className="mt-2 space-y-1 text-muted-foreground">
                                                    <p>Base Fee: ₦{formData.base_drop_fee.toLocaleString()}</p>
                                                    <p>Per KM: ₦{formData.price_per_km.toLocaleString()}</p>
                                                    <p>Per Slot: ₦{formData.price_per_slot.toLocaleString()}</p>
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                </div>

                                <div className="p-4 bg-green-50 border border-green-200 rounded-sm">
                                    <div className="flex items-start gap-3">
                                        <CheckCircle2 className="w-5 h-5 text-green-600 flex-shrink-0 mt-0.5" />
                                        <div>
                                            <h4 className="font-medium text-green-900">{isEdit ? 'Looks good?' : 'Ready to go live'}</h4>
                                            <p className="text-sm text-green-700 mt-1">
                                                {isEdit
                                                    ? 'Changes show up immediately for merchants choosing a logistics company.'
                                                    : 'Merchants will see you under "Logistics company" when they create a delivery, and jobs go to your drivers per your dispatch settings.'}
                                            </p>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        )}

                        {/* Navigation Buttons */}
                        <div className="flex justify-between gap-2 mt-8 pt-6 border-t">
                            <Button
                                type="button"
                                variant="outline"
                                onClick={handleBack}
                                disabled={currentStep === 1}
                                className="rounded-sm"
                            >
                                <ArrowLeft className="w-4 h-4 mr-2" />
                                Back
                            </Button>

                            <div className="flex gap-2">
                                {currentStep < 4 && (
                                    <Button
                                        type="button"
                                        variant={isEdit ? 'outline' : 'default'}
                                        onClick={handleNext}
                                        className="rounded-sm"
                                        data-testid="next-step-btn"
                                    >
                                        Next
                                        <ArrowRight className="w-4 h-4 ml-2" />
                                    </Button>
                                )}
                                {(isEdit || currentStep === 4) && (
                                    <Button
                                        type="button"
                                        onClick={handleSubmit}
                                        disabled={submitting}
                                        className="rounded-sm bg-green-600 hover:bg-green-700"
                                        data-testid="submit-registration-btn"
                                    >
                                        {submitting ? (
                                            <Loader2 className="w-4 h-4 animate-spin mr-2" />
                                        ) : (
                                            <Truck className="w-4 h-4 mr-2" />
                                        )}
                                        {isEdit ? 'Save changes' : 'Publish listing'}
                                    </Button>
                                )}
                            </div>
                        </div>
                    </CardContent>
                </Card>
            </div>
        </DashboardLayout>
    );
}
