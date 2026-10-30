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

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const VEHICLE_TYPES = [
    { id: 'bicycle', label: 'Bicycle', icon: '🚲', description: 'Pedal-powered delivery' },
    { id: 'motorcycle', label: 'Motorcycle', icon: '🏍️', description: 'Bike / okada' },
    { id: 'car', label: 'Car / Sedan', icon: '🚗', description: 'Standard car delivery' },
    { id: 'minivan', label: 'Minivan', icon: '🚐', description: 'Small van / Sienna' },
    { id: 'van', label: 'Van', icon: '🚛', description: 'Delivery / panel van' },
    { id: 'bus', label: 'Bus', icon: '🚌', description: 'Bus / coaster' },
    { id: 'truck', label: 'Truck', icon: '🚚', description: 'Heavy-duty truck' },
];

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
    });

    useEffect(() => {
        // Check if user already completed onboarding
        if (user?.driver_onboarding_complete) {
            setExistingVehicle({
                vehicle_type: user.vehicle_type,
                vehicle_plate: user.vehicle_plate,
                vehicle_make: user.vehicle_make,
                vehicle_model_name: user.vehicle_model_name,
                vehicle_year: user.vehicle_year,
                vehicle_color: user.vehicle_color,
            });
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

        setLoading(true);
        try {
            const payload = {
                ...formData,
                vehicle_year: formData.vehicle_year ? parseInt(formData.vehicle_year) : null,
            };

            if (existingVehicle) {
                await axios.put(`${API}/driver/vehicle`, payload);
                toast.success('Vehicle details updated!');
            } else {
                await axios.post(`${API}/driver/vehicle`, payload);
                toast.success('Vehicle registered! You can now accept delivery jobs.');
            }

            if (refreshUser) await refreshUser();
            navigate('/driver');
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to save vehicle info');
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
                        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                            {VEHICLE_TYPES.map((vt) => {
                                const isSelected = formData.vehicle_type === vt.id;
                                return (
                                    <button
                                        key={vt.id}
                                        type="button"
                                        onClick={() => setFormData({ ...formData, vehicle_type: vt.id })}
                                        className={`p-4 rounded-xl border-2 transition-all duration-200 text-center group
                                            ${isSelected 
                                                ? 'border-violet-500 bg-violet-50 dark:bg-violet-950/30 shadow-md shadow-violet-500/10' 
                                                : 'border-border hover:border-violet-300 hover:bg-muted/50'
                                            }`}
                                    >
                                        <span className="text-3xl block mb-2">{vt.icon}</span>
                                        <span className={`text-sm font-semibold block ${isSelected ? 'text-violet-700 dark:text-violet-400' : ''}`}>
                                            {vt.label}
                                        </span>
                                        <span className="text-xs text-muted-foreground">{vt.description}</span>
                                        {isSelected && (
                                            <CheckCircle2 className="w-4 h-4 text-violet-600 mx-auto mt-2" />
                                        )}
                                    </button>
                                );
                            })}
                        </div>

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
                                <Label htmlFor="vehicle_color">Vehicle Color</Label>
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

                        {/* Photo uploads — URL-based for now */}
                        <div className="space-y-2">
                            <Label htmlFor="vehicle_photo_url" className="flex items-center gap-1.5">
                                <Camera className="w-4 h-4" />
                                Vehicle Photo URL
                            </Label>
                            <Input
                                id="vehicle_photo_url"
                                name="vehicle_photo_url"
                                placeholder="https://... (front view of your vehicle)"
                                value={formData.vehicle_photo_url}
                                onChange={handleChange}
                                className="rounded-sm h-11"
                            />
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="driver_licence_url" className="flex items-center gap-1.5">
                                <FileText className="w-4 h-4" />
                                Driver's Licence Photo URL
                            </Label>
                            <Input
                                id="driver_licence_url"
                                name="driver_licence_url"
                                placeholder="https://... (photo of your licence)"
                                value={formData.driver_licence_url}
                                onChange={handleChange}
                                className="rounded-sm h-11"
                            />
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

                        <div className="bg-muted/50 rounded-xl p-6 border space-y-4">
                            <div className="flex items-center gap-4">
                                <span className="text-4xl">
                                    {VEHICLE_TYPES.find(vt => vt.id === formData.vehicle_type)?.icon || '🚗'}
                                </span>
                                <div>
                                    <h3 className="font-semibold text-lg">
                                        {formData.vehicle_make} {formData.vehicle_model_name}
                                    </h3>
                                    <p className="text-sm text-muted-foreground">
                                        {VEHICLE_TYPES.find(vt => vt.id === formData.vehicle_type)?.label}
                                        {formData.vehicle_year && ` • ${formData.vehicle_year}`}
                                        {formData.vehicle_color && ` • ${formData.vehicle_color}`}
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
