import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import {
    Bike, Car, Truck, Bus, ArrowRight, ArrowLeft, CheckCircle2, 
    Loader2, Upload, Camera, FileText
} from 'lucide-react';
import axios from 'axios';
import FileUpload from '@/components/FileUpload';
import { VehicleTypePicker, vehicleImage } from '@/components/VehicleTypePicker';
import { usePublicConfig, useVehicleOptions } from '@/hooks/usePublicConfig';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Presentation only — the list of types (and their labels) comes from the backend
// vehicle catalogue (GET /api/config/public → vehicles), so web, mobile and the API agree.
const VEHICLE_META = {
    bicycle: { icon: '🚲', description: 'Pedal-powered delivery' },
    motorcycle: { icon: '🏍️', description: 'Bike / okada' },
    tricycle: { icon: '🛺', description: 'Keke / tuk-tuk' },
    car: { icon: '🚗', description: 'Standard car delivery' },
    minivan: { icon: '🚐', description: 'Small van / Sienna' },
    van: { icon: '🚛', description: 'Delivery / panel van' },
    bus: { icon: '🚌', description: 'Bus / coaster — needs seat count' },
    truck: { icon: '🚚', description: 'Heavy-duty truck' },
    reefer_truck: { icon: '🧊', description: 'Refrigerated / cold-chain truck' },
    tanker: { icon: '🛢️', description: 'Liquid / fuel tanker' },
};

const VEHICLE_MAKES = [
    'Toyota', 'Honda', 'Bajaj', 'Hyundai', 'Kia', 'Suzuki', 'Nissan',
    'Mercedes-Benz', 'Ford', 'Volkswagen', 'BMW', 'Peugeot', 'Innoson',
    'Mitsubishi', 'Isuzu', 'Mazda', 'Chevrolet', 'TVS', 'Yamaha', 'Other',
];

const CURRENT_YEAR = new Date().getFullYear();
const YEARS = Array.from({ length: 30 }, (_, i) => CURRENT_YEAR - i);

export default function DriverOnboardingPage() {
    const { user, refreshUser } = useAuth();
    const navigate = useNavigate();
    const { vehicles } = usePublicConfig();
    const vehicleOptions = useVehicleOptions();
    const VEHICLE_TYPES = vehicleOptions.map((v) => ({
        id: v.value, label: v.label, ...(VEHICLE_META[v.value] || { icon: '🚗', description: '' }),
    }));
    const [step, setStep] = useState(1);
    const [loading, setLoading] = useState(false);
    const [existingVehicle, setExistingVehicle] = useState(null);

    const [formData, setFormData] = useState({
        vehicle_type: '',
        vehicle_plate: '',
        vehicle_make: '',
        vehicle_model_name: '',
        vehicle_year: '',
        vehicle_color: '',
        vehicle_photo_url: '',
        driver_licence_url: '',
        vehicle_seats: '',
        vehicle_fuel_type: '',
        vehicle_body_type: '',
    });
    const needsSeats = (vehicles.seated_types || ['bus']).includes(formData.vehicle_type);
    const isPedal = (vehicles.pedal_types || ['bicycle']).includes(formData.vehicle_type);
    const fuelOptions = vehicles.fuel_types || [];
    const needsBody = (vehicles.body_type_vehicles || ['truck']).includes(formData.vehicle_type);
    const bodyOptions = vehicles.body_types || [
        { value: 'open', label: 'Open body (flatbed / tipper)' },
        { value: 'closed', label: 'Closed body (box / container)' },
    ];
    const fuelLabel = (v) => (v === 'none' ? 'No engine (pedal)' : fuelOptions.find((f) => f.value === v)?.label || v);

    useEffect(() => {
        // Check if user already completed onboarding
        if (user?.driver_onboarding_complete) {
            const current = {
                vehicle_type: user.vehicle_type === 'bike' ? 'motorcycle' : (user.vehicle_type || ''),
                vehicle_plate: user.vehicle_plate || '',
                vehicle_make: user.vehicle_make || '',
                vehicle_model_name: user.vehicle_model_name || '',
                vehicle_year: user.vehicle_year || '',
                vehicle_color: user.vehicle_color || '',
                vehicle_photo_url: user.vehicle_photo_url || '',
                vehicle_seats: user.vehicle_seats || '',
                vehicle_fuel_type: user.vehicle_fuel_type || '',
                vehicle_body_type: user.vehicle_body_type || '',
            };
            setExistingVehicle(current);
            // Edit form starts from what's on file
            setFormData((prev) => ({ ...prev, ...current }));
        }
    }, [user]);

    const handleChange = (e) => {
        setFormData({ ...formData, [e.target.name]: e.target.value });
    };

    const handleSubmit = async () => {
        if (!formData.vehicle_type || !formData.vehicle_plate || !formData.vehicle_make || !formData.vehicle_model_name) {
            toast.error('Please fill in all required vehicle details');
            return;
        }
        if (!formData.vehicle_photo_url) {
            toast.error('Add a photo of your vehicle (front view, plate visible)');
            return;
        }
        if (needsSeats && !(parseInt(formData.vehicle_seats) > 0)) {
            toast.error('Enter the number of passenger seats');
            return;
        }
        if (!isPedal && !formData.vehicle_fuel_type) {
            toast.error('Choose what powers your vehicle (petrol, diesel, CNG, electric…)');
            return;
        }
        if (!isPedal && !formData.vehicle_color.trim()) {
            toast.error("Add your vehicle's colour — senders use it to spot you");
            return;
        }
        if (needsBody && !formData.vehicle_body_type) {
            toast.error('Is your truck open or closed?');
            return;
        }

        setLoading(true);
        try {
            const payload = {
                ...formData,
                vehicle_year: formData.vehicle_year ? parseInt(formData.vehicle_year) : null,
                vehicle_seats: needsSeats ? parseInt(formData.vehicle_seats) : null,
                vehicle_fuel_type: isPedal ? 'none' : formData.vehicle_fuel_type,
                vehicle_body_type: needsBody ? formData.vehicle_body_type : null,
                vehicle_color: formData.vehicle_color.trim() || null,
                vehicle_photo_url: formData.vehicle_photo_url || null,
                driver_licence_url: formData.driver_licence_url || null,
            };

            if (existingVehicle) {
                await axios.put(`${API}/driver/vehicle`, payload);
                toast.success('Vehicle details updated!');
            } else {
                await axios.post(`${API}/driver/vehicle`, payload);
                toast.success(user?.verification_status === 'verified'
                    ? 'Vehicle registered! Go online to start receiving jobs.'
                    : 'Vehicle registered! Finish ID verification to start receiving jobs.');
            }

            if (refreshUser) await refreshUser();
            navigate(user?.verification_status === 'verified' ? '/driver' : '/verification');
        } catch (error) {
            toast.error(apiError(error, 'Failed to save vehicle info'));
        } finally {
            setLoading(false);
        }
    };

    const totalSteps = 3;
    const progress = (step / totalSteps) * 100;

    return (
        <DashboardLayout>
            <div className="max-w-2xl mx-auto py-8 px-4">
                {/* Header */}
                <div className="text-center mb-8">
                    <div className="w-16 h-16 bg-gradient-to-br from-violet-500 to-violet-700 rounded-2xl flex items-center justify-center mx-auto mb-4 shadow-lg">
                        <Truck className="w-8 h-8 text-white" />
                    </div>
                    <h1 className="font-heading font-bold text-3xl mb-2">
                        {existingVehicle ? 'Update Your Vehicle' : 'Set Up Your Vehicle'}
                    </h1>
                    <p className="text-muted-foreground">
                        {existingVehicle 
                            ? 'Update your vehicle details below'
                            : 'Complete your vehicle profile to start earning with strapQ'
                        }
                    </p>
                </div>

                {/* Progress Bar */}
                <div className="mb-8">
                    <div className="flex justify-between text-xs text-muted-foreground mb-2">
                        <span>Step {step} of {totalSteps}</span>
                        <span>{Math.round(progress)}%</span>
                    </div>
                    <div className="h-2 bg-muted rounded-full overflow-hidden">
                        <div 
                            className="h-full bg-gradient-to-r from-violet-500 to-violet-700 rounded-full transition-all duration-500"
                            style={{ width: `${progress}%` }}
                        />
                    </div>
                    <div className="flex justify-between mt-2">
                        {['Vehicle Type', 'Vehicle Details', 'Review'].map((label, i) => (
                            <span 
                                key={label} 
                                className={`text-xs font-medium ${i + 1 <= step ? 'text-violet-600' : 'text-muted-foreground'}`}
                            >
                                {label}
                            </span>
                        ))}
                    </div>
                </div>

                {/* Step 1: Vehicle Type */}
                {step === 1 && (
                    <div className="space-y-4">
                        <h2 className="font-semibold text-lg mb-4">What do you drive?</h2>
                        <VehicleTypePicker
                            value={formData.vehicle_type}
                            onChange={(v) => v && setFormData({ ...formData, vehicle_type: v })}
                        />

                        <div className="flex justify-end mt-6">
                            <Button
                                onClick={() => {
                                    if (!formData.vehicle_type) {
                                        toast.error('Please select a vehicle type');
                                        return;
                                    }
                                    setStep(2);
                                }}
                                className="bg-gradient-to-r from-violet-500 to-violet-700 hover:from-violet-600 hover:to-violet-800"
                            >
                                Next: Vehicle Details
                                <ArrowRight className="w-4 h-4 ml-2" />
                            </Button>
                        </div>
                    </div>
                )}

                {/* Step 2: Vehicle Details */}
                {step === 2 && (
                    <div className="space-y-5">
                        <h2 className="font-semibold text-lg mb-4">Vehicle Details</h2>

                        <div className="space-y-2">
                            <Label htmlFor="vehicle_plate">License Plate Number *</Label>
                            <Input
                                id="vehicle_plate"
                                name="vehicle_plate"
                                placeholder="e.g. LAG-234-AB"
                                value={formData.vehicle_plate}
                                onChange={handleChange}
                                className="rounded-sm h-11 uppercase"
                            />
                        </div>

                        <div className="grid grid-cols-2 gap-4">
                            <div className="space-y-2">
                                <Label htmlFor="vehicle_make">Vehicle Make *</Label>
                                <select
                                    id="vehicle_make"
                                    name="vehicle_make"
                                    value={formData.vehicle_make}
                                    onChange={handleChange}
                                    className="flex h-11 w-full rounded-sm border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                                >
                                    <option value="">Select...</option>
                                    {VEHICLE_MAKES.map(make => (
                                        <option key={make} value={make}>{make}</option>
                                    ))}
                                </select>
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="vehicle_model_name">Model *</Label>
                                <Input
                                    id="vehicle_model_name"
                                    name="vehicle_model_name"
                                    placeholder="e.g. Hilux, Corolla, Boxer"
                                    value={formData.vehicle_model_name}
                                    onChange={handleChange}
                                    className="rounded-sm h-11"
                                />
                            </div>
                        </div>

                        <div className="grid grid-cols-2 gap-4">
                            <div className="space-y-2">
                                <Label htmlFor="vehicle_year">Year of Manufacture</Label>
                                <select
                                    id="vehicle_year"
                                    name="vehicle_year"
                                    value={formData.vehicle_year}
                                    onChange={handleChange}
                                    className="flex h-11 w-full rounded-sm border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                                >
                                    <option value="">Select...</option>
                                    {YEARS.map(y => (
                                        <option key={y} value={y}>{y}</option>
                                    ))}
                                </select>
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="vehicle_color">Vehicle Colour {!isPedal && '*'}</Label>
                                <Input
                                    id="vehicle_color"
                                    name="vehicle_color"
                                    placeholder="e.g. White, Black, Silver"
                                    value={formData.vehicle_color}
                                    onChange={handleChange}
                                    className="rounded-sm h-11"
                                />
                            </div>
                        </div>

                        {!isPedal && (
                            <div className="space-y-2">
                                <Label>What powers it? *</Label>
                                <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Fuel type" data-testid="fuel-type">
                                    {fuelOptions.map((f) => (
                                        <button
                                            key={f.value}
                                            type="button"
                                            role="radio"
                                            aria-checked={formData.vehicle_fuel_type === f.value}
                                            onClick={() => setFormData((p) => ({ ...p, vehicle_fuel_type: f.value }))}
                                            className={`rounded-full border-2 px-3 py-1.5 text-sm ${formData.vehicle_fuel_type === f.value ? 'border-violet-600 bg-violet-50 font-medium' : 'border-border hover:border-violet-300'}`}
                                            data-testid={`fuel-${f.value}`}
                                        >
                                            {f.label}
                                        </button>
                                    ))}
                                </div>
                            </div>
                        )}

                        {needsBody && (
                            <div className="space-y-2">
                                <Label>Truck body *</Label>
                                <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Truck body" data-testid="truck-body">
                                    {bodyOptions.map((b) => (
                                        <button key={b.value} type="button" role="radio" aria-checked={formData.vehicle_body_type === b.value}
                                            onClick={() => setFormData((p) => ({ ...p, vehicle_body_type: b.value }))}
                                            className={`rounded-full border-2 px-3 py-1.5 text-sm ${formData.vehicle_body_type === b.value ? 'border-violet-600 bg-violet-50 font-medium' : 'border-border hover:border-violet-300'}`}
                                            data-testid={`body-${b.value}`}>
                                            {b.label}
                                        </button>
                                    ))}
                                </div>
                            </div>
                        )}

                        {needsSeats && (
                            <div className="space-y-2">
                                <Label htmlFor="vehicle_seats">Passenger seats *</Label>
                                <Input
                                    id="vehicle_seats"
                                    name="vehicle_seats"
                                    type="number"
                                    min="1"
                                    max="120"
                                    placeholder="e.g. 14"
                                    value={formData.vehicle_seats}
                                    onChange={handleChange}
                                    className="rounded-sm h-11"
                                    data-testid="vehicle-seats"
                                />
                            </div>
                        )}

                        {/* Photos (optional) — uploaded to strapQ storage */}
                        <div className="grid sm:grid-cols-2 gap-4">
                            <div className="space-y-2">
                                <Label className="flex items-center gap-1.5">
                                    <Camera className="w-4 h-4" />
                                    Vehicle photo <span className="text-destructive">*</span>
                                </Label>
                                <FileUpload
                                    type="image"
                                    category="vehicles"
                                    compact
                                    existingUrl={formData.vehicle_photo_url || undefined}
                                    label="Front view, number plate visible"
                                    onUploadComplete={(d) => setFormData((f) => ({ ...f, vehicle_photo_url: d.url }))}
                                />
                            </div>
                            <div className="space-y-2">
                                <Label className="flex items-center gap-1.5">
                                    <FileText className="w-4 h-4" />
                                    Driver's licence & vehicle papers
                                </Label>
                                <p className="text-xs text-muted-foreground rounded-sm border p-3 bg-muted/30">
                                    You'll photograph your licence, NIN and (optionally) vehicle registration with your camera in the
                                    Verification step right after this — uploads from the gallery aren't accepted.
                                </p>
                            </div>
                        </div>

                        <div className="flex justify-between mt-6">
                            <Button variant="outline" onClick={() => setStep(1)}>
                                <ArrowLeft className="w-4 h-4 mr-2" />
                                Back
                            </Button>
                            <Button
                                onClick={() => {
                                    if (!formData.vehicle_plate || !formData.vehicle_make || !formData.vehicle_model_name) {
                                        toast.error('Please fill in plate, make, and model');
                                        return;
                                    }
                                    if (!isPedal && !formData.vehicle_fuel_type) {
                                        toast.error('Choose what powers your vehicle');
                                        return;
                                    }
                                    if (!isPedal && !formData.vehicle_color.trim()) {
                                        toast.error("Add your vehicle's colour");
                                        return;
                                    }
                                    if (needsBody && !formData.vehicle_body_type) {
                                        toast.error('Is your truck open or closed?');
                                        return;
                                    }
                                    setStep(3);
                                }}
                                className="bg-gradient-to-r from-violet-500 to-violet-700 hover:from-violet-600 hover:to-violet-800"
                            >
                                Review
                                <ArrowRight className="w-4 h-4 ml-2" />
                            </Button>
                        </div>
                    </div>
                )}

                {/* Step 3: Review & Submit */}
                {step === 3 && (
                    <div className="space-y-6">
                        <h2 className="font-semibold text-lg mb-4">Review Your Vehicle</h2>

                        <p className="text-xs text-muted-foreground -mt-2">Senders and recipients see your vehicle type, colour, make/model, plate number, fuel type{needsBody ? ', truck body' : ''}{needsSeats ? ', seats' : ''} and photo so they can recognise you.</p>
                        <div className="bg-muted/50 rounded-xl p-6 border space-y-4">
                            <div className="flex items-center gap-4">
                                <span className="text-4xl">
                                    {formData.vehicle_type ? <img src={vehicleImage(formData.vehicle_type)} alt="" className="w-14 h-14 object-contain inline-block" /> : '🚗'}
                                </span>
                                <div>
                                    <h3 className="font-semibold text-lg">
                                        {formData.vehicle_make} {formData.vehicle_model_name}
                                    </h3>
                                    <p className="text-sm text-muted-foreground">
                                        {VEHICLE_TYPES.find(vt => vt.id === formData.vehicle_type)?.label}
                                        {formData.vehicle_year && ` • ${formData.vehicle_year}`}
                                        {formData.vehicle_color && ` • ${formData.vehicle_color}`}
                                        {(isPedal || formData.vehicle_fuel_type) && ` • ${fuelLabel(isPedal ? 'none' : formData.vehicle_fuel_type)}`}
                                        {needsBody && formData.vehicle_body_type && ` • ${formData.vehicle_body_type === 'open' ? 'Open body' : 'Closed body'}`}
                                        {needsSeats && formData.vehicle_seats && ` • ${formData.vehicle_seats} seats`}
                                    </p>
                                </div>
                            </div>

                            <div className="grid grid-cols-2 gap-4 pt-4 border-t">
                                <div>
                                    <span className="text-xs text-muted-foreground block">License Plate</span>
                                    <span className="font-mono font-semibold text-sm">{formData.vehicle_plate.toUpperCase()}</span>
                                </div>
                                <div>
                                    <span className="text-xs text-muted-foreground block">Type</span>
                                    <Badge variant="outline">{formData.vehicle_type}</Badge>
                                </div>
                                {formData.vehicle_photo_url && (
                                    <div className="col-span-2">
                                        <span className="text-xs text-muted-foreground block mb-1">Vehicle Photo</span>
                                        <span className="text-xs text-green-600 flex items-center gap-1">
                                            <CheckCircle2 className="w-3 h-3" /> Provided
                                        </span>
                                    </div>
                                )}
                                {formData.driver_licence_url && (
                                    <div className="col-span-2">
                                        <span className="text-xs text-muted-foreground block mb-1">Driver's Licence</span>
                                        <span className="text-xs text-green-600 flex items-center gap-1">
                                            <CheckCircle2 className="w-3 h-3" /> Provided
                                        </span>
                                    </div>
                                )}
                            </div>
                        </div>

                        <div className="p-4 bg-violet-50 dark:bg-violet-950/20 border border-violet-200 dark:border-violet-800 rounded-lg">
                            <p className="text-sm text-violet-700 dark:text-violet-300">
                                <strong>What happens next?</strong> After submitting, you'll be able to accept delivery jobs immediately. 
                                Complete your identity verification from the Verification page to increase your trust tier and get more jobs.
                            </p>
                        </div>

                        <div className="flex justify-between">
                            <Button variant="outline" onClick={() => setStep(2)}>
                                <ArrowLeft className="w-4 h-4 mr-2" />
                                Edit Details
                            </Button>
                            <Button
                                onClick={handleSubmit}
                                disabled={loading}
                                className="bg-gradient-to-r from-violet-500 to-violet-700 hover:from-violet-600 hover:to-violet-800"
                            >
                                {loading ? (
                                    <Loader2 className="w-5 h-5 animate-spin" />
                                ) : (
                                    <>
                                        {existingVehicle ? 'Update Vehicle' : 'Submit & Start Earning'}
                                        <ArrowRight className="w-4 h-4 ml-2" />
                                    </>
                                )}
                            </Button>
                        </div>
                    </div>
                )}
            </div>
        </DashboardLayout>
    );
}
