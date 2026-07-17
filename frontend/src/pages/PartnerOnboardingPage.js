import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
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
    FileCheck
} from 'lucide-react';
import { toast } from 'sonner';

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
    { id: 2, title: 'Coverage Zones', icon: MapPin },
    { id: 3, title: 'Pricing Model', icon: DollarSign },
    { id: 4, title: 'Review & Submit', icon: FileCheck }
];

export default function PartnerOnboardingPage() {
    const { user } = useAuth();
    const navigate = useNavigate();
    const [currentStep, setCurrentStep] = useState(1);
    const [submitting, setSubmitting] = useState(false);
    
    // Form state
    const [formData, setFormData] = useState({
        business_name: user?.business_name || '',
        description: '',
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

    const handleNext = () => {
        if (currentStep === 1 && !formData.business_name) {
            toast.error('Please enter your business name');
            return;
        }
        if (currentStep === 2 && formData.coverage_zones.length === 0) {
            toast.error('Please add at least one coverage zone');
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
        toast.success('Coverage zone added');
    };

    const removeCoverageZone = (index) => {
        setFormData(prev => ({
            ...prev,
            coverage_zones: prev.coverage_zones.filter((_, i) => i !== index)
        }));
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
        const key = `${origin}->${destination}`;
        setFormData(prev => ({
            ...prev,
            static_rates: { ...prev.static_rates, [key]: parseFloat(rate) || 0 }
        }));
    };

    const handleSubmit = async () => {
        setSubmitting(true);
        try {
            await axios.post(`${API}/logistics-partners`, formData);
            toast.success('Successfully registered as a logistics partner!');
            navigate('/dashboard');
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to register. Please try again.');
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <DashboardLayout>
            <div className="max-w-3xl mx-auto space-y-6">
                {/* Header */}
                <div className="text-center">
                    <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="partner-onboarding-title">
                        Become a Logistics Partner
                    </h1>
                    <p className="text-muted-foreground mt-2">
                        Register your logistics business to receive orders from e-commerce merchants
                    </p>
                </div>

                {/* Progress Steps */}
                <div className="flex items-center justify-center gap-2">
                    {STEPS.map((step, index) => (
                        <div key={step.id} className="flex items-center">
                            <div 
                                className={`flex items-center gap-2 px-3 py-2 rounded-sm transition-colors ${
                                    currentStep === step.id 
                                        ? 'bg-primary text-primary-foreground' 
                                        : currentStep > step.id 
                                            ? 'bg-green-100 text-green-700'
                                            : 'bg-muted text-muted-foreground'
                                }`}
                            >
                                {currentStep > step.id ? (
                                    <CheckCircle2 className="w-4 h-4" />
                                ) : (
                                    <step.icon className="w-4 h-4" />
                                )}
                                <span className="hidden sm:inline text-sm font-medium">{step.title}</span>
                            </div>
                            {index < STEPS.length - 1 && (
                                <div className={`w-8 h-0.5 mx-1 ${currentStep > step.id ? 'bg-green-500' : 'bg-muted'}`} />
                            )}
                        </div>
                    ))}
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
                                    <h2 className="font-heading font-bold text-xl">Coverage Zones</h2>
                                    <p className="text-sm text-muted-foreground">Define the areas you can pick up and deliver to</p>
                                </div>

                                {/* Existing Zones */}
                                {formData.coverage_zones.length > 0 && (
                                    <div className="space-y-3 mb-6">
                                        <Label>Your Coverage Zones</Label>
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
                                    <h3 className="font-medium">Add New Zone</h3>
                                    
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
                                        Add Coverage Zone
                                    </Button>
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
                                                Set fixed prices for each route (e.g., Lagos → Abuja = ₦5,000)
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
                                {formData.pricing_model === 'static' && formData.coverage_zones.length > 0 && (
                                    <div className="space-y-4 pt-4 border-t">
                                        <Label>Set Flat Rates for Your Routes</Label>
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
                                            <h3 className="font-medium">Coverage Zones ({formData.coverage_zones.length})</h3>
                                        </div>
                                        <div className="space-y-2">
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
                                            <h4 className="font-medium text-green-900">Ready to Submit</h4>
                                            <p className="text-sm text-green-700 mt-1">
                                                Once registered, merchants can discover and connect with your logistics service.
                                                You&apos;ll receive notifications when businesses request to partner with you.
                                            </p>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        )}

                        {/* Navigation Buttons */}
                        <div className="flex justify-between mt-8 pt-6 border-t">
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

                            {currentStep < 4 ? (
                                <Button
                                    type="button"
                                    onClick={handleNext}
                                    className="rounded-sm"
                                    data-testid="next-step-btn"
                                >
                                    Next
                                    <ArrowRight className="w-4 h-4 ml-2" />
                                </Button>
                            ) : (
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
                                    Register as Partner
                                </Button>
                            )}
                        </div>
                    </CardContent>
                </Card>
            </div>
        </DashboardLayout>
    );
}
