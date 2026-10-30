import { useState, useMemo } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { 
    Package, ArrowRight, ArrowLeft, Loader2, 
    Store, Truck, User, ShieldCheck, Building2, Bike,
    CheckCircle2, MessageCircle, Warehouse
} from 'lucide-react';

const ROLES = [
    {
        id: 'merchant',
        label: 'Business / Merchant',
        icon: Store,
        description: 'Send goods, book storage, manage deliveries.',
        details: 'Create orders, track shipments, integrate your store.',
        color: 'from-blue-500 to-blue-700',
        badge: 'Most Popular',
        requirements: 'Director name, NIN document & number',
    },
    {
        id: 'provider',
        label: 'Logistics Provider',
        icon: Building2,
        description: 'Run a logistics business — transport and/or warehousing.',
        details: 'Manage fleet, drivers, warehouses. Set pricing & routes.',
        color: 'from-emerald-500 to-emerald-700',
        badge: null,
        requirements: 'Director info, NIN, CAC registration',
    },
    {
        id: 'driver',
        label: 'Driver / Rider',
        icon: Bike,
        description: 'Drive your own vehicle and earn per delivery.',
        details: 'Like inDrive — accept jobs, negotiate prices, track earnings.',
        color: 'from-violet-500 to-violet-700',
        badge: null,
        requirements: 'NIN, driver licence, vehicle details',
    },
    {
        id: 'basic',
        label: 'Personal',
        icon: User,
        description: 'Receive deliveries and track packages.',
        details: 'Minimal account — no verification needed.',
        color: 'from-slate-500 to-slate-700',
        badge: null,
        requirements: 'Phone number only',
    },
];

const BUSINESS_TYPES = [
    { value: 'ecommerce', label: 'E-Commerce' },
    { value: 'manufacturing', label: 'Manufacturing' },
    { value: 'logistics', label: 'Logistics / 3PL' },
    { value: 'agriculture', label: 'Agriculture' },
    { value: 'fmcg', label: 'FMCG / Consumer Goods' },
    { value: 'pharmaceutical', label: 'Pharmaceutical' },
    { value: 'retail', label: 'Retail' },
    { value: 'food_beverage', label: 'Food & Beverage' },
    { value: 'other', label: 'Other' },
];

const NIGERIAN_STATES = [
    'Abia', 'Adamawa', 'Akwa Ibom', 'Anambra', 'Bauchi', 'Bayelsa', 'Benue', 'Borno',
    'Cross River', 'Delta', 'Ebonyi', 'Edo', 'Ekiti', 'Enugu', 'FCT', 'Gombe', 'Imo',
    'Jigawa', 'Kaduna', 'Kano', 'Katsina', 'Kebbi', 'Kogi', 'Kwara', 'Lagos', 'Nasarawa',
    'Niger', 'Ogun', 'Ondo', 'Osun', 'Oyo', 'Plateau', 'Rivers', 'Sokoto', 'Taraba',
    'Yobe', 'Zamfara',
].sort();

const resolveRole = (roleStr) => {
    if (!roleStr) return null;
    const r = roleStr.toLowerCase();
    if (['sender', 'merchant', 'business'].includes(r)) return 'merchant';
    if (['carrier', 'provider', 'logistics'].includes(r)) return 'provider';
    if (['driver', 'rider'].includes(r)) return 'driver';
    if (['basic', 'personal', 'receiver'].includes(r)) return 'basic';
    return null;
};

export default function RegisterPage() {
    const [searchParams] = useSearchParams();
    const queryRole = resolveRole(searchParams.get('role'));
    const [selectedRole, setSelectedRole] = useState(queryRole || null);
    const [step, setStep] = useState(queryRole ? 2 : 1); // Auto-advance to form if role passed in URL
    const [formData, setFormData] = useState({
        full_name: '',
        email: '',
        phone: '',
        whatsapp_number: '',
        business_name: '',
        business_type: '',
        business_address: '',
        business_city: '',
        business_state: '',
        offers_transportation: false,
        offers_warehousing: false,
        password: '',
        confirm_password: '',
    });
    const [loading, setLoading] = useState(false);
    const { register } = useAuth();
    const navigate = useNavigate();

    const handleChange = (e) => {
        const { name, value, type, checked } = e.target;
        setFormData({ ...formData, [name]: type === 'checkbox' ? checked : value });
    };

    const handleSubmit = async (e) => {
        e.preventDefault();

        if (!formData.full_name || !formData.email || !formData.password) {
            toast.error('Please fill in all required fields');
            return;
        }

        if (selectedRole !== 'basic' && !formData.phone) {
            toast.error('Phone number is required');
            return;
        }

        if (selectedRole === 'provider' && !formData.business_name) {
            toast.error('Business name is required for logistics providers');
            return;
        }

        if (selectedRole === 'provider' && !formData.offers_transportation && !formData.offers_warehousing) {
            toast.error('Please select at least one service type (Transportation or Warehousing)');
            return;
        }

        if (formData.password !== formData.confirm_password) {
            toast.error('Passwords do not match');
            return;
        }

        if (formData.password.length < 6) {
            toast.error('Password must be at least 6 characters');
            return;
        }

        setLoading(true);
        try {
            const { confirm_password, ...data } = formData;
            const result = await register({ ...data, intended_role: selectedRole });
            toast.success('Account created successfully!');
            // Show DVA deferred toast for drivers/providers
            if (result?.dva_setup_deferred) {
                toast.info(
                    'Your dedicated virtual account (DVA) is still being set up. You can retry from your Wallet page.',
                    { duration: 6000 }
                );
            }
            if (selectedRole === 'driver') {
                navigate('/driver/onboarding');
            } else if (selectedRole === 'basic') {
                navigate('/dashboard');
            } else {
                navigate('/verification');
            }
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Registration failed');
        } finally {
            setLoading(false);
        }
    };

    // ── Step 1: Role Selection ──
    if (step === 1) {
        return (
            <div className="min-h-screen flex">
                {/* Left Panel */}
                <div className="hidden lg:block flex-1 relative bg-gradient-to-br from-blue-900 via-blue-800 to-emerald-900">
                    <div className="absolute inset-0 bg-[url('data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNjAiIGhlaWdodD0iNjAiIHZpZXdCb3g9IjAgMCA2MCA2MCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48ZyBmaWxsPSJub25lIiBmaWxsLXJ1bGU9ImV2ZW5vZGQiPjxnIGZpbGw9IiNmZmYiIGZpbGwtb3BhY2l0eT0iMC4wNCI+PHBhdGggZD0iTTM2IDE4YzAtOS45NC04LjA2LTE4LTE4LTE4UzAgOC4wNiAwIDE4czguMDYgMTggMTggMTggMTgtOC4wNiAxOC0xOHoiLz48L2c+PC9nPjwvc3ZnPg==')] opacity-30" />
                    <div className="absolute inset-0 flex items-center justify-center p-12">
                        <div className="text-center text-white max-w-md">
                            <div className="w-16 h-16 bg-white/10 backdrop-blur-sm rounded-2xl flex items-center justify-center mx-auto mb-6 border border-white/20">
                                <Package className="w-8 h-8" />
                            </div>
                            <h2 className="font-heading font-bold text-4xl mb-4">Join the Grid</h2>
                            <p className="opacity-80 text-lg leading-relaxed">
                                Whether you move goods, manage fleets, drive, or receive packages — strapQ connects you to the right partners.
                            </p>
                            <div className="mt-8 flex items-center justify-center gap-2 text-sm opacity-60">
                                <ShieldCheck className="w-4 h-4" />
                                <span>Document verification &bull; DVA wallet &bull; Real-time tracking</span>
                            </div>
                        </div>
                    </div>
                </div>

                {/* Right Panel - Role Cards */}
                <div className="flex-1 flex items-center justify-center p-6 md:p-8 overflow-y-auto bg-background">
                    <div className="w-full max-w-lg py-8">
                        <Link to="/" className="flex items-center gap-2 mb-8" data-testid="register-logo">
                            <div className="w-10 h-10 bg-primary rounded-sm flex items-center justify-center">
                                <Package className="w-6 h-6 text-primary-foreground" />
                            </div>
                            <span className="font-heading font-bold text-2xl tracking-tight">strapQ</span>
                        </Link>

                        <h1 className="font-heading font-bold text-3xl mb-2">How will you use strapQ?</h1>
                        <p className="text-muted-foreground mb-8">Choose your primary role. You can add more roles later.</p>

                        <div className="space-y-3">
                            {ROLES.map((role) => {
                                const Icon = role.icon;
                                const isSelected = selectedRole === role.id;
                                return (
                                    <button
                                        key={role.id}
                                        type="button"
                                        onClick={() => setSelectedRole(role.id)}
                                        className={`w-full text-left p-4 rounded-lg border-2 transition-all duration-200 group relative
                                            ${isSelected 
                                                ? 'border-primary bg-primary/5 shadow-md shadow-primary/10' 
                                                : 'border-border hover:border-primary/30 hover:bg-muted/50'
                                            }`}
                                        data-testid={`role-${role.id}`}
                                    >
                                        <div className="flex items-start gap-4">
                                            <div className={`w-11 h-11 rounded-lg bg-gradient-to-br ${role.color} flex items-center justify-center shrink-0 transition-transform ${isSelected ? 'scale-110' : 'group-hover:scale-105'}`}>
                                                <Icon className="w-5 h-5 text-white" />
                                            </div>
                                            <div className="flex-1 min-w-0">
                                                <div className="flex items-center gap-2 mb-1">
                                                    <span className="font-semibold text-sm">{role.label}</span>
                                                    {role.badge && (
                                                        <Badge variant="secondary" className="text-[10px] px-1.5 py-0">
                                                            {role.badge}
                                                        </Badge>
                                                    )}
                                                </div>
                                                <p className="text-sm text-muted-foreground leading-snug">{role.description}</p>
                                                {isSelected && (
                                                    <div className="mt-2 pt-2 border-t border-border/50">
                                                        <p className="text-xs text-muted-foreground">{role.details}</p>
                                                        <p className="text-xs text-primary/70 mt-1 flex items-center gap-1">
                                                            <ShieldCheck className="w-3 h-3" />
                                                            {role.requirements}
                                                        </p>
                                                    </div>
                                                )}
                                            </div>
                                            {isSelected && (
                                                <CheckCircle2 className="w-5 h-5 text-primary shrink-0 mt-0.5" />
                                            )}
                                        </div>
                                    </button>
                                );
                            })}
                        </div>

                        <Button
                            onClick={() => step === 1 && selectedRole && setStep(2)}
                            disabled={!selectedRole}
                            className="w-full rounded-sm h-11 mt-6"
                            data-testid="register-continue-btn"
                        >
                            Continue as {ROLES.find(r => r.id === selectedRole)?.label || '...'}
                            <ArrowRight className="w-4 h-4 ml-2" />
                        </Button>

                        <p className="text-center text-muted-foreground mt-6 text-sm">
                            Already have an account?{' '}
                            <Link to="/login" className="text-foreground font-medium hover:underline">
                                Sign in
                            </Link>
                        </p>
                    </div>
                </div>
            </div>
        );
    }

    // ── Step 2: Registration Form ──
    const roleInfo = ROLES.find(r => r.id === selectedRole);
    const RoleIcon = roleInfo?.icon || Package;
    const showBusinessName = selectedRole === 'merchant' || selectedRole === 'provider';
    const showPhone = selectedRole !== 'basic';
    const showBusinessType = selectedRole === 'merchant' || selectedRole === 'provider';
    const showServiceTypes = selectedRole === 'provider';

    return (
        <div className="min-h-screen flex">
            {/* Left Panel */}
            <div className="hidden lg:block flex-1 relative bg-gradient-to-br from-blue-900 via-blue-800 to-emerald-900">
                <div className="absolute inset-0 bg-[url('data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNjAiIGhlaWdodD0iNjAiIHZpZXdCb3g9IjAgMCA2MCA2MCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48ZyBmaWxsPSJub25lIiBmaWxsLXJ1bGU9ImV2ZW5vZGQiPjxnIGZpbGw9IiNmZmYiIGZpbGwtb3BhY2l0eT0iMC4wNCI+PHBhdGggZD0iTTM2IDE4YzAtOS45NC04LjA2LTE4LTE4LTE4UzAgOC4wNiAwIDE4czguMDYgMTggMTggMTggMTgtOC4wNiAxOC0xOHoiLz48L2c+PC9nPjwvc3ZnPg==')] opacity-30" />
                <div className="absolute inset-0 flex items-center justify-center p-12">
                    <div className="text-center text-white max-w-md">
                        <div className={`w-16 h-16 bg-gradient-to-br ${roleInfo?.color} rounded-2xl flex items-center justify-center mx-auto mb-6 shadow-lg`}>
                            <RoleIcon className="w-8 h-8 text-white" />
                        </div>
                        <h2 className="font-heading font-bold text-3xl mb-3">
                            Registering as {roleInfo?.label}
                        </h2>
                        <p className="opacity-80">{roleInfo?.details}</p>
                    </div>
                </div>
            </div>

            {/* Right Panel - Form */}
            <div className="flex-1 flex items-center justify-center p-6 md:p-8 overflow-y-auto">
                <div className="w-full max-w-md py-8">
                    <button 
                        onClick={() => setStep(1)}
                        className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground mb-6 transition-colors"
                    >
                        <ArrowLeft className="w-4 h-4" /> Change role
                    </button>

                    <Link to="/" className="flex items-center gap-2 mb-8" data-testid="register-logo">
                        <div className="w-10 h-10 bg-primary rounded-sm flex items-center justify-center">
                            <Package className="w-6 h-6 text-primary-foreground" />
                        </div>
                        <span className="font-heading font-bold text-2xl tracking-tight">strapQ</span>
                    </Link>

                    <h1 className="font-heading font-bold text-3xl mb-2">Create your account</h1>
                    <div className="text-muted-foreground mb-8 text-sm">
                        <Badge variant="outline" className="mr-2">
                            <RoleIcon className="w-3 h-3 mr-1" />
                            {roleInfo?.label}
                        </Badge>
                        {selectedRole === 'basic' 
                            ? 'Quick sign-up — no verification needed'
                            : selectedRole === 'driver'
                            ? 'Vehicle details collected after sign-up'
                            : 'Verification required after sign-up'
                        }
                    </div>

                    <form onSubmit={handleSubmit} className="space-y-5">
                        <div className="space-y-2">
                            <Label htmlFor="full_name">Full Name *</Label>
                            <Input
                                id="full_name"
                                name="full_name"
                                placeholder={selectedRole === 'provider' ? "Director's Full Name" : "John Doe"}
                                value={formData.full_name}
                                onChange={handleChange}
                                className="rounded-sm h-11"
                                data-testid="register-name-input"
                            />
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="email">Email *</Label>
                            <Input
                                id="email"
                                name="email"
                                type="email"
                                placeholder="you@business.com"
                                value={formData.email}
                                onChange={handleChange}
                                className="rounded-sm h-11"
                                data-testid="register-email-input"
                            />
                        </div>

                        {showPhone && (
                            <>
                                <div className="space-y-2">
                                    <Label htmlFor="phone">Phone Number *</Label>
                                    <Input
                                        id="phone"
                                        name="phone"
                                        placeholder="+234 800 000 0000"
                                        value={formData.phone}
                                        onChange={handleChange}
                                        className="rounded-sm h-11"
                                        data-testid="register-phone-input"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <Label htmlFor="whatsapp_number" className="flex items-center gap-1.5">
                                        <MessageCircle className="w-3.5 h-3.5 text-green-600" />
                                        WhatsApp Number
                                        <span className="text-xs text-muted-foreground">(if different)</span>
                                    </Label>
                                    <Input
                                        id="whatsapp_number"
                                        name="whatsapp_number"
                                        placeholder="Same as phone if blank"
                                        value={formData.whatsapp_number}
                                        onChange={handleChange}
                                        className="rounded-sm h-11"
                                        data-testid="register-whatsapp-input"
                                    />
                                </div>
                            </>
                        )}

                        {showBusinessName && (
                            <div className="space-y-2">
                                <Label htmlFor="business_name">
                                    Business Name {selectedRole === 'merchant' ? '(Optional)' : '*'}
                                </Label>
                                <Input
                                    id="business_name"
                                    name="business_name"
                                    placeholder={selectedRole === 'provider' ? "Your Logistics Company" : "Your Company Ltd"}
                                    value={formData.business_name}
                                    onChange={handleChange}
                                    className="rounded-sm h-11"
                                    data-testid="register-business-input"
                                />
                            </div>
                        )}

                        {showBusinessType && (
                            <div className="space-y-2">
                                <Label htmlFor="business_type">Business Type</Label>
                                <select
                                    id="business_type"
                                    name="business_type"
                                    value={formData.business_type}
                                    onChange={handleChange}
                                    className="flex h-11 w-full rounded-sm border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                                    data-testid="register-business-type"
                                >
                                    <option value="">Select type...</option>
                                    {BUSINESS_TYPES.map(bt => (
                                        <option key={bt.value} value={bt.value}>{bt.label}</option>
                                    ))}
                                </select>
                            </div>
                        )}

                        {showServiceTypes && (
                            <div className="space-y-3 p-4 bg-muted/50 rounded-lg border">
                                <Label className="text-sm font-semibold">What services do you offer? *</Label>
                                <div className="space-y-2">
                                    <label className="flex items-center gap-3 cursor-pointer p-2 rounded-md hover:bg-background transition-colors">
                                        <input
                                            type="checkbox"
                                            name="offers_transportation"
                                            checked={formData.offers_transportation}
                                            onChange={handleChange}
                                            className="w-4 h-4 rounded border-input accent-primary"
                                            data-testid="register-transport-checkbox"
                                        />
                                        <Truck className="w-4 h-4 text-emerald-600" />
                                        <div>
                                            <span className="text-sm font-medium">Transportation</span>
                                            <p className="text-xs text-muted-foreground">Fleet delivery, courier, last-mile</p>
                                        </div>
                                    </label>
                                    <label className="flex items-center gap-3 cursor-pointer p-2 rounded-md hover:bg-background transition-colors">
                                        <input
                                            type="checkbox"
                                            name="offers_warehousing"
                                            checked={formData.offers_warehousing}
                                            onChange={handleChange}
                                            className="w-4 h-4 rounded border-input accent-primary"
                                            data-testid="register-warehouse-checkbox"
                                        />
                                        <Warehouse className="w-4 h-4 text-blue-600" />
                                        <div>
                                            <span className="text-sm font-medium">Warehousing / Storage</span>
                                            <p className="text-xs text-muted-foreground">Warehouses, dark stores, fulfillment centres, cold storage</p>
                                        </div>
                                    </label>
                                </div>
                            </div>
                        )}

                        <div className="grid grid-cols-2 gap-4">
                            <div className="space-y-2">
                                <Label htmlFor="password">Password *</Label>
                                <Input
                                    id="password"
                                    name="password"
                                    type="password"
                                    placeholder="Min 6 chars"
                                    value={formData.password}
                                    onChange={handleChange}
                                    className="rounded-sm h-11"
                                    data-testid="register-password-input"
                                />
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="confirm_password">Confirm *</Label>
                                <Input
                                    id="confirm_password"
                                    name="confirm_password"
                                    type="password"
                                    placeholder="Repeat"
                                    value={formData.confirm_password}
                                    onChange={handleChange}
                                    className="rounded-sm h-11"
                                    data-testid="register-confirm-password-input"
                                />
                            </div>
                        </div>

                        <Button
                            type="submit"
                            className="w-full rounded-sm h-11"
                            disabled={loading}
                            data-testid="register-submit-btn"
                        >
                            {loading ? (
                                <Loader2 className="w-5 h-5 animate-spin" />
                            ) : (
                                <>Create Account <ArrowRight className="w-4 h-4 ml-2" /></>
                            )}
                        </Button>
                    </form>

                    <p className="text-center text-muted-foreground mt-6 text-sm">
                        Already have an account?{' '}
                        <Link to="/login" className="text-foreground font-medium hover:underline" data-testid="register-login-link">
                            Sign in
                        </Link>
                    </p>
                </div>
            </div>
        </div>
    );
}
