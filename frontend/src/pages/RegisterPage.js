import { useState, useMemo } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { PasswordInput } from '@/components/PasswordInput';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { 
    Package, ArrowRight, ArrowLeft, Loader2, 
    Store, Truck, User, ShieldCheck, Building2, Bike,
    CheckCircle2, MessageCircle, Warehouse
} from 'lucide-react';
import { businessTypeGroups } from '@/lib/businessTypes';
import { useFeatures } from '@/hooks/usePublicConfig';
import { apiError } from '@/lib/apiError';
import { afterLoginPath } from '@/lib/nextPath';

const ROLES = [
    {
        id: 'merchant',
        label: 'Business / Merchant',
        icon: Store,
        description: 'Registered companies and sole proprietors / traders.',
        details: 'Create orders, track shipments, integrate your store.',
        color: 'from-blue-500 to-blue-700',
        badge: 'Most Popular',
        requirements: 'Owner or director NIN; CAC documents if registered',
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
        requirements: 'NIN, driver licence, selfie, vehicle details',
    },
    {
        id: 'basic',
        label: 'Personal sender',
        icon: User,
        description: 'For yourself — not a business. Send, receive and track packages.',
        details: 'Book a rider for anything you need moved. Selling or trading? Choose Business (sole proprietors included).',
        color: 'from-slate-500 to-slate-700',
        badge: null,
        requirements: 'Email + WhatsApp number',
    },
];

const SERVICES = [
    {
        name: 'offers_transportation',
        label: 'Transportation',
        hint: 'Courier, last-mile, haulage — your own riders & vehicles',
        icon: Truck,
        tone: 'emerald',
    },
    {
        name: 'offers_warehousing',
        label: 'Storage',
        hint: 'Warehouses, cold rooms, dark stores, fulfilment',
        icon: Warehouse,
        tone: 'blue',
    },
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
    const features = useFeatures();
    // Logistics providers join in launch Phase 2
    const storageOnly = !features.providers && features.storage_listings;   // Phase 1: list storage space only
    const roleAvailable = (id) => id !== 'provider' || features.providers || features.storage_listings;
    const roleCard = (role) => (role.id === 'provider' && storageOnly
        ? { ...role, label: 'Storage Owner', description: 'List your warehouse or storage space and earn rent.',
            details: 'Businesses rent your space monthly or yearly — you receive the rent in your strapQ wallet.' }
        : role);
    const urlRole = resolveRole(searchParams.get('role'));
    const queryRole = urlRole && roleAvailable(urlRole) ? urlRole : null;
    const [selectedRole, setSelectedRole] = useState(queryRole || null);
    const [step, setStep] = useState(queryRole ? 2 : 1); // Auto-advance to form if role passed in URL
    const [formData, setFormData] = useState({
        full_name: '',
        email: '',
        phone: '',
        whatsapp_number: '',
        business_name: '',
        business_type: '',
        business_structure: '',
        business_address: '',
        business_city: '',
        business_state: '',
        offers_transportation: false,
        offers_warehousing: false,
        password: '',
        confirm_password: '',
    });
    const [noEmail, setNoEmail] = useState(false);   // "I don't have an email" (phone becomes the login)
    // "I don't have an email" — personal senders and unregistered businesses (sole proprietors) only
    const canSkipEmail = selectedRole === 'basic'
        || (selectedRole === 'merchant' && (!formData.business_structure || formData.business_structure === 'sole_proprietor'));
    const skipEmail = canSkipEmail && noEmail;
    const [loading, setLoading] = useState(false);
    const { register } = useAuth();
    const navigate = useNavigate();

    const handleChange = (e) => {
        const { name, value, type, checked } = e.target;
        setFormData({ ...formData, [name]: type === 'checkbox' ? checked : value });
    };

    // Business type options follow the role and (for providers) the ticked services
    const typeGroups = useMemo(
        () => businessTypeGroups(selectedRole, {
            transport: formData.offers_transportation,
            storage: formData.offers_warehousing,
        }),
        [selectedRole, formData.offers_transportation, formData.offers_warehousing]
    );

    const toggleService = (name) => {
        setFormData(prev => {
            const next = { ...prev, [name]: !prev[name] };
            // Drop a specialty that no longer matches the services offered
            const valid = businessTypeGroups(selectedRole, {
                transport: next.offers_transportation,
                storage: next.offers_warehousing,
            }).some(g => g.options.some(o => o.value === next.business_type));
            return valid ? next : { ...next, business_type: '' };
        });
    };

    const handleSubmit = async (e) => {
        e.preventDefault();

        if (!formData.full_name || (!formData.email && !canSkipEmail) || !formData.password) {
            toast.error('Please fill in all required fields');
            return;
        }
        if (!formData.email && canSkipEmail && !noEmail) {
            toast.error('Add your email, or tick "I don\'t have an email address"');
            return;
        }

        if ((formData.phone || '').replace(/\D/g, '').length < 10) {
            toast.error(selectedRole === 'basic' ? 'Add your WhatsApp number' : 'Phone number is required');
            return;
        }

        if (selectedRole === 'merchant' && !formData.business_structure) {
            toast.error('Choose your business type (sole proprietor, business name or company)');
            return;
        }

        if (selectedRole === 'provider' && !formData.business_name) {
            toast.error('Business name is required for logistics providers');
            return;
        }

        if (selectedRole === 'provider' && !storageOnly && !formData.offers_transportation && !formData.offers_warehousing) {
            toast.error('Tick what you offer — Transportation, Storage or both');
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
            if (!data.business_structure) delete data.business_structure;   // personal senders & drivers
            if (canSkipEmail && noEmail) {          // phone-only account: logs in with the phone number
                delete data.email;
                data.no_email = true;
            }
            const result = await register({
                ...data,
                intended_role: selectedRole,
                ...(selectedRole === 'provider' && storageOnly ? { offers_warehousing: true, offers_transportation: false } : {}),
            });
            toast.success('Account created successfully!');
            // Show DVA deferred toast for drivers/providers
            if (result?.dva_setup_deferred) {
                toast.info(
                    'Your dedicated virtual account (DVA) is still being set up. You can retry from your Wallet page.',
                    { duration: 6000 }
                );
            }
            if (searchParams.get('next')) {
                // e.g. accepting a team invite: continue where the user came from
                navigate(afterLoginPath());
            } else if (selectedRole === 'driver') {
                navigate('/driver/onboarding');
            } else if (selectedRole === 'basic') {
                navigate('/dashboard');
            } else if (selectedRole === 'provider' && storageOnly) {
                navigate('/storage/listings?welcome=1');
            } else if (selectedRole === 'provider' && formData.offers_transportation) {
                // Straight into a short, prefilled carrier listing (skippable)
                navigate('/partner-onboarding?welcome=1');
            } else {
                navigate('/verification');
            }
        } catch (error) {
            toast.error(apiError(error, 'Registration failed'));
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
                                const available = roleAvailable(role.id);
                                role = roleCard(role);
                                const isSelected = available && selectedRole === role.id;
                                return (
                                    <button
                                        key={role.id}
                                        type="button"
                                        onClick={() => available && setSelectedRole(role.id)}
                                        disabled={!available}
                                        aria-disabled={!available}
                                        className={`w-full text-left p-4 rounded-lg border-2 transition-all duration-200 group relative
                                            ${!available
                                                ? 'border-dashed border-border opacity-60 cursor-not-allowed'
                                                : isSelected 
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
                                                    {!available ? (
                                                        <Badge variant="outline" className="text-[10px] px-1.5 py-0">Coming soon</Badge>
                                                    ) : role.badge && (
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
                            Continue as {(selectedRole && roleCard(ROLES.find(r => r.id === selectedRole) || {}).label) || '...'}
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
    const found = ROLES.find(r => r.id === selectedRole);
    const roleInfo = found ? roleCard(found) : undefined;
    const RoleIcon = roleInfo?.icon || Package;
    const showBusinessName = selectedRole === 'merchant' || selectedRole === 'provider';
    const showPhone = true;   // everyone: senders find recipients by phone (personal senders: WhatsApp number)
    const showBusinessType = selectedRole === 'merchant' || selectedRole === 'provider';
    // Storage-only phase: storage is implied, no transport option
    const showServiceTypes = selectedRole === 'provider' && !storageOnly;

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
                            {!skipEmail && (
                                <>
                                    <Label htmlFor="email">Email *</Label>
                                    <Input
                                        id="email"
                                        name="email"
                                        type="email"
                                        placeholder={selectedRole === 'basic' ? 'you@example.com' : 'you@business.com'}
                                        value={formData.email}
                                        onChange={handleChange}
                                        className="rounded-sm h-11"
                                        data-testid="register-email-input"
                                    />
                                </>
                            )}
                            {canSkipEmail && (
                                <label className="flex items-start gap-2 text-sm cursor-pointer" data-testid="register-no-email">
                                    <input type="checkbox" className="mt-0.5 rounded" checked={noEmail}
                                        onChange={(e) => { setNoEmail(e.target.checked); if (e.target.checked) setFormData((p) => ({ ...p, email: '' })); }} />
                                    <span>
                                        I don't have an email address
                                        {noEmail && <span className="block text-xs text-muted-foreground">You'll log in with your phone number below. You can add an email later in your profile.</span>}
                                    </span>
                                </label>
                            )}
                        </div>

                        {showPhone && (
                            <>
                                <div className="space-y-2">
                                    <Label htmlFor="phone">{selectedRole === 'basic' ? 'WhatsApp number *' : 'Phone Number *'}</Label>
                                    <Input
                                        id="phone"
                                        name="phone"
                                        type="tel"
                                        inputMode="tel"
                                        placeholder={selectedRole === 'basic' ? 'e.g. 0803 123 4567' : '+234 800 000 0000'}
                                        value={formData.phone}
                                        onChange={handleChange}
                                        className="rounded-sm h-11"
                                        data-testid="register-phone-input"
                                    />
                                    {selectedRole === 'basic' && (
                                        <p className="text-xs text-muted-foreground">
                                            When someone sends you a delivery with this number (or your email), it shows up in your account with the delivery code.
                                        </p>
                                    )}
                                </div>
                                {/* #toggle: WhatsApp number field shows only when features.whatsapp (backend WHATSAPP_ENABLED) */}
                                {features.whatsapp && selectedRole !== 'basic' && (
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
                                )}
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

                        {showServiceTypes && (
                            <div className="space-y-2">
                                <Label className="text-sm font-semibold">
                                    What do you offer? * <span className="font-normal text-xs text-muted-foreground">— tick one or both</span>
                                </Label>
                                <div className="grid grid-cols-2 gap-3">
                                    {SERVICES.map(({ name, label, hint, icon: Icon, tone }) => {
                                        const on = formData[name];
                                        return (
                                            <label
                                                key={name}
                                                className={`relative cursor-pointer rounded-lg border-2 p-3 transition-all duration-200 select-none
                                                    ${on
                                                        ? (tone === 'emerald' ? 'border-emerald-500 bg-emerald-50 dark:bg-emerald-950/30' : 'border-blue-500 bg-blue-50 dark:bg-blue-950/30') + ' shadow-sm scale-[1.02]'
                                                        : 'border-border hover:border-primary/30 hover:bg-muted/50'}`}
                                            >
                                                <input
                                                    type="checkbox"
                                                    name={name}
                                                    checked={on}
                                                    onChange={() => toggleService(name)}
                                                    className="sr-only"
                                                    data-testid={name === 'offers_transportation' ? 'register-transport-checkbox' : 'register-warehouse-checkbox'}
                                                />
                                                {on && <CheckCircle2 className={`absolute top-2 right-2 w-4 h-4 ${tone === 'emerald' ? 'text-emerald-600' : 'text-blue-600'}`} />}
                                                <Icon className={`w-6 h-6 mb-2 transition-transform ${on ? 'scale-110' : ''} ${tone === 'emerald' ? 'text-emerald-600' : 'text-blue-600'}`} />
                                                <div className="text-sm font-semibold">{label}</div>
                                                <p className="text-[11px] leading-snug text-muted-foreground mt-0.5">{hint}</p>
                                            </label>
                                        );
                                    })}
                                </div>
                                {formData.offers_transportation && (
                                    <p className="text-xs text-emerald-700 dark:text-emerald-400 flex items-center gap-1">
                                        <Truck className="w-3 h-3" /> Next you&apos;ll set up your carrier listing so merchants can book you.
                                    </p>
                                )}
                            </div>
                        )}

                        {showBusinessType && (
                            <div className="space-y-2">
                                <Label htmlFor="business_structure">Business type {selectedRole === 'merchant' ? '*' : ''}</Label>
                                <select
                                    id="business_structure"
                                    name="business_structure"
                                    value={formData.business_structure}
                                    onChange={handleChange}
                                    className="flex h-11 w-full rounded-sm border border-input bg-background px-3 py-2 text-sm"
                                    data-testid="register-business-structure"
                                >
                                    <option value="">Select...</option>
                                    <option value="sole_proprietor">Sole proprietor / trader (not registered with CAC)</option>
                                    <option value="business_name">Registered business name (BN)</option>
                                    <option value="limited_company">Limited company (RC)</option>
                                    <option value="partnership">Partnership</option>
                                    <option value="ngo">NGO / association</option>
                                </select>
                                <p className="text-xs text-muted-foreground">Decides what we ask for at verification: owner's NIN for sole proprietors, plus CAC documents for registered businesses.</p>
                            </div>
                        )}

                        {showBusinessType && typeGroups.length > 0 && (
                            <div className="space-y-2">
                                <Label htmlFor="business_type">
                                    {selectedRole === 'provider' ? 'Specialty' : 'Industry'}
                                </Label>
                                <select
                                    id="business_type"
                                    name="business_type"
                                    value={formData.business_type}
                                    onChange={handleChange}
                                    className="flex h-11 w-full rounded-sm border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                                    data-testid="register-business-type"
                                >
                                    <option value="">Select...</option>
                                    {typeGroups.map(({ group, options }) => {
                                        const items = options.map(bt => (
                                            <option key={bt.value} value={bt.value}>{bt.label}</option>
                                        ));
                                        return group
                                            ? <optgroup key={group} label={group}>{items}</optgroup>
                                            : items;
                                    })}
                                </select>
                            </div>
                        )}

                        <div className="grid grid-cols-2 gap-4">
                            <div className="space-y-2">
                                <Label htmlFor="password">Password *</Label>
                                <PasswordInput
                                    id="password"
                                    name="password"
                                    placeholder="Min 6 chars"
                                    value={formData.password}
                                    onChange={handleChange}
                                    className="rounded-sm h-11"
                                    data-testid="register-password-input"
                                />
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="confirm_password">Confirm *</Label>
                                <PasswordInput
                                    id="confirm_password"
                                    name="confirm_password"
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
