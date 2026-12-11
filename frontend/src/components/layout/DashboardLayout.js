import { useState, useEffect } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth, ROLE_LABELS } from '@/contexts/AuthContext';
import { useFeatures } from '@/hooks/usePublicConfig';
import { usePermissionsSafe, BusinessSwitcherSlot } from '@/components/layout/permissionsBridge';
import { apiError } from '@/lib/apiError';
import {
    DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel,
    DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { usePushNotifications } from '@/hooks/usePushNotifications';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { NotificationBell } from '@/components/NotificationBell';
import {
    Package,
    LayoutDashboard,
    Truck,
    ShoppingCart,
    Key,
    LogOut,
    Menu,
    X,
    ChevronLeft,
    ChevronRight,
    Warehouse,
    Users,
    Map,
    BellRing,
    Building2,
    TrendingDown,
    Wallet,
    ShieldCheck,
    ShoppingBag,
    User,
    Calendar,
    Bike,
    DollarSign,
    AlertCircle,
    Layers,
    Store,
    Send,
    Check,
    ChevronsUpDown,
    Inbox,
    LifeBuoy,
    Route as RouteIcon,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { toast } from 'sonner';

// Nav items may declare:
//   feature: launch-phase flag that must be on (config.feature_flags — providers/storage/fleet/iot)
//   perm:    team permission required when acting for a business (see Team page)
//   requires: user flag that must be truthy
const merchantNavItems = [
    { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/orders', label: 'Orders', icon: ShoppingCart, perm: 'orders:view' },
    { path: '/orders/new', label: 'New Delivery', icon: Package, perm: 'orders:create' },
    { path: '/my-drivers', label: 'My Drivers', icon: Users, perm: 'orders:view' },
    { path: '/return-trips', label: 'Return Trips', icon: RouteIcon, perm: 'orders:create' },
    { path: '/businesses', label: 'Find Businesses', icon: Building2 },
    { path: '/orders/bulk', label: 'Bulk Dispatch', icon: Layers, perm: 'orders:create' },
    { path: '/stores', label: 'Stores & Pickups', icon: Store, perm: 'stores:manage' },
    { path: '/map', label: 'Asset Map', icon: Map, feature: 'fleet' },
    { path: '/schedules', label: 'Schedules', icon: Calendar, feature: 'providers' },
    { path: '/wallet', label: 'Wallet', icon: Wallet, perm: 'wallet:view' },
    { path: '/storage', label: 'Find Storage', icon: Warehouse, feature: 'storage_listings' },
    { path: '/price-alerts', label: 'Price Alerts', icon: TrendingDown, feature: 'storage' },
    { path: '/carrier-roster', label: 'Logistics Partners', icon: Truck, feature: 'providers' },
    { path: '/ecommerce', label: 'E-Commerce', icon: ShoppingBag, perm: 'integrations:manage' },
    { path: '/api-keys', label: 'API Keys', icon: Key, perm: 'api_keys:manage' },
    { path: '/team', label: 'Team', icon: Users, perm: 'team:manage' },
    { path: '/verification', label: 'Verification', icon: ShieldCheck, ownerOnly: true },
    { path: '/support', label: 'Help & support', icon: LifeBuoy },
    { path: '/profile', label: 'Profile', icon: User },
];

const providerNavItems = [
    { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/storage/listings', label: 'My Storage', icon: Warehouse, feature: 'storage_listings' },
    { path: '/storage/requests', label: 'Storage Requests', icon: Inbox, feature: 'storage_listings' },
    { path: '/businesses', label: 'Find Businesses', icon: Building2 },
    // Transport services: hidden until logistics providers go live (launch Phase 2)
    { path: '/driver', label: 'Driver App', icon: Truck, feature: 'providers' },
    { path: '/map', label: 'Asset Map', icon: Map, feature: 'fleet' },
    { path: '/assets', label: 'My Assets', icon: Warehouse, feature: 'fleet' },
    { path: '/fleet', label: 'Fleet', icon: Truck, feature: 'fleet' },
    { path: '/orders', label: 'Jobs', icon: ShoppingCart, feature: 'providers' },
    { path: '/schedules/manage', label: 'My Schedules', icon: Calendar, feature: 'providers' },
    { path: '/wallet', label: 'Wallet', icon: Wallet },
    { path: '/verification', label: 'Verification', icon: ShieldCheck },
    { path: '/partner-onboarding', label: 'Carrier Listing', icon: Building2, requires: 'offers_transportation', feature: 'providers' },
    { path: '/support', label: 'Help & support', icon: LifeBuoy },
    { path: '/profile', label: 'Profile', icon: User },
];

const driverNavItems = [
    { path: '/driver', label: 'Jobs & Offers', icon: Truck },
    { path: '/wallet', label: 'Earnings & Wallet', icon: Wallet },
    { path: '/driver/onboarding', label: 'My Vehicle', icon: Bike },
    { path: '/verification', label: 'Verification', icon: ShieldCheck },
    { path: '/support', label: 'Help & support', icon: LifeBuoy },
    { path: '/profile', label: 'Profile', icon: User },
];

const basicNavItems = [
    { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/orders/new', label: 'Send a Package', icon: Send, perm: 'orders:create' },
    { path: '/orders', label: 'My Packages', icon: Package, perm: 'orders:view' },
    { path: '/my-drivers', label: 'My Drivers', icon: Users, perm: 'orders:view' },
    { path: '/return-trips', label: 'Return Trips', icon: RouteIcon, perm: 'orders:create' },
    { path: '/businesses', label: 'Find Businesses', icon: Building2 },
    { path: '/wallet', label: 'Wallet', icon: Wallet, perm: 'wallet:view' },
    { path: '/storage', label: 'Find Storage', icon: Warehouse, feature: 'storage_listings' },
    { path: '/support', label: 'Help & support', icon: LifeBuoy },
    { path: '/profile', label: 'Profile', icon: User },
];

// Roles anyone can take on from the switcher (providers join in launch Phase 2).
const ADDABLE_ROLES = [
    { role: 'merchant', hint: 'Send deliveries for a business' },
    { role: 'basic', hint: 'Send & receive personal packages' },
    { role: 'driver', hint: 'Earn by delivering with your vehicle' },
    { role: 'provider', hint: 'Run a logistics company', feature: 'providers' },
    // Storage-only providers while transport providers wait for Phase 2
    { role: 'provider', hint: 'List your warehouse or storage space', feature: 'storage_listings', unlessFeature: 'providers' },
];

const ROLE_ICONS = { merchant: ShoppingCart, basic: User, driver: Bike, provider: Warehouse };

export const DashboardLayout = ({ children }) => {
    const { user, logout, switchRole, heldRoles } = useAuth();
    const features = useFeatures();
    const { can, isOwner } = usePermissionsSafe();
    const [sidebarOpen, setSidebarOpen] = useState(true);
    const [mobileOpen, setMobileOpen] = useState(false);
    const [showNotificationPrompt, setShowNotificationPrompt] = useState(false);
    const location = useLocation();
    const navigate = useNavigate();

    const {
        isSupported: pushSupported,
        isSubscribed: pushSubscribed,
        permission: pushPermission,
        loading: pushLoading,
        subscribe: subscribePush,
        unsubscribe: unsubscribePush
    } = usePushNotifications();

    const activeRole = user?.active_role || 'merchant';
    const navItemsMap = {
        merchant: merchantNavItems,
        provider: providerNavItems,
        driver: driverNavItems,
        basic: basicNavItems,
    };
    // Items can depend on a launch flag, a team permission, or a user flag
    const navItems = (navItemsMap[activeRole] || merchantNavItems)
        .filter(item => !item.feature || features[item.feature])
        .filter(item => !item.perm || can(item.perm))
        .filter(item => !item.ownerOnly || isOwner)
        .filter(item => !item.requires || user?.[item.requires]);

    const switchableRoles = heldRoles.filter(r => r !== 'provider' || features.providers || features.storage_listings);
    const addableRoles = ADDABLE_ROLES.filter(r => !heldRoles.includes(r.role)
        && (!r.feature || features[r.feature]) && (!r.unlessFeature || !features[r.unlessFeature]));
    const ActiveRoleIcon = ROLE_ICONS[activeRole] || ShoppingCart;

    const isDriver = activeRole === 'driver';
    const showDriverOnboarding = isDriver && !user?.driver_onboarding_complete;

    // Show notification prompt on first load if not subscribed
    useEffect(() => {
        if (pushSupported && !pushSubscribed && pushPermission === 'default') {
            const dismissed = localStorage.getItem('strapq_push_dismissed');
            if (!dismissed) {
                const timer = setTimeout(() => setShowNotificationPrompt(true), 3000);
                return () => clearTimeout(timer);
            }
        }
    }, [pushSupported, pushSubscribed, pushPermission]);

    const handleEnableNotifications = async () => {
        const success = await subscribePush();
        if (success) {
            toast.success('Notifications enabled!', { description: "You'll receive alerts for job updates" });
        } else {
            toast.error('Could not enable notifications');
        }
        setShowNotificationPrompt(false);
    };

    const dismissNotificationPrompt = () => {
        localStorage.setItem('strapq_push_dismissed', 'true');
        setShowNotificationPrompt(false);
    };

    const toggleNotifications = async () => {
        if (pushSubscribed) {
            await unsubscribePush();
            toast.info('Notifications disabled');
        } else {
            const success = await subscribePush();
            if (success) {
                toast.success('Notifications enabled!');
            }
        }
    };
    const pushControls = { supported: pushSupported, subscribed: pushSubscribed, loading: pushLoading, toggle: toggleNotifications };

    const handleLogout = () => {
        logout();
        navigate('/');
    };

    const handleSwitchRole = async (role) => {
        if (!role || role === activeRole) return;
        try {
            await switchRole(role);
            toast.success(`Switched to ${ROLE_LABELS[role] || role}`);
            navigate(role === 'driver' ? (user?.driver_onboarding_complete ? '/driver' : '/driver/onboarding') : '/dashboard');
        } catch (error) {
            toast.error(apiError(error, 'Could not switch role'));
        }
    };

    return (
        <div className="min-h-screen bg-background" data-role={user?.active_role}>
            {/* Notification Prompt Banner */}
            {showNotificationPrompt && (
                <div className="fixed top-0 left-0 right-0 bg-gradient-to-r from-emerald-600 to-teal-600 text-white py-3 px-4 z-[60] flex items-center justify-between gap-4 shadow-lg" data-testid="push-notification-banner">
                    <div className="flex items-center gap-3">
                        <BellRing className="w-5 h-5 animate-pulse" />
                        <span className="text-sm font-medium">Enable notifications to stay updated on your jobs</span>
                    </div>
                    <div className="flex items-center gap-2">
                        <Button
                            size="sm"
                            variant="secondary"
                            onClick={handleEnableNotifications}
                            disabled={pushLoading}
                            data-testid="enable-notifications-btn"
                        >
                            {pushLoading ? 'Enabling...' : 'Enable'}
                        </Button>
                        <Button
                            size="sm"
                            variant="ghost"
                            className="text-white hover:bg-white/20"
                            onClick={dismissNotificationPrompt}
                            data-testid="dismiss-notifications-btn"
                        >
                            <X className="w-4 h-4" />
                        </Button>
                    </div>
                </div>
            )}

            {/* Mobile Header */}
            <div className={cn(
                "lg:hidden fixed left-0 right-0 h-16 bg-card border-b z-40 flex items-center justify-between px-4",
                showNotificationPrompt ? "top-12" : "top-0"
            )}>
                <Link to="/dashboard" className="flex items-center gap-2">
                    <img src="/strapq-logo.png" alt="strapQ" className="w-8 h-8 object-contain" />
                    <span className="font-heading font-bold text-lg text-[#0952b5]">strapQ</span>
                </Link>
                <div className="flex items-center gap-2">
                    <NotificationBell push={pushControls} />
                    <Button variant="ghost" size="icon" onClick={() => setMobileOpen(!mobileOpen)} data-testid="mobile-menu-toggle">
                        {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
                    </Button>
                </div>
            </div>

            {/* Mobile Sidebar Overlay */}
            {mobileOpen && (
                <div className="lg:hidden fixed inset-0 bg-black/50 z-40" onClick={() => setMobileOpen(false)} />
            )}

            {/* Sidebar */}
            <aside
                className={cn(
                    "fixed top-0 left-0 h-screen bg-card border-r z-50 transition-all duration-200 flex flex-col",
                    sidebarOpen ? "w-64" : "w-[72px]",
                    mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
                )}
            >
                {/* Logo */}
                <div className="h-16 border-b flex items-center justify-between px-4">
                    <Link to="/dashboard" className="flex items-center gap-2">
                        <img src="/strapq-logo.png" alt="strapQ" className="w-8 h-8 object-contain flex-shrink-0" />
                        {sidebarOpen && <span className="font-heading font-bold text-lg text-[#0952b5]">strapQ</span>}
                    </Link>
                    <div className="flex items-center gap-1">
                        {sidebarOpen && (
                            <span className="hidden lg:flex">
                                <NotificationBell size="sm" push={pushControls} />
                            </span>
                        )}
                        <Button
                            variant="ghost"
                            size="icon"
                            className="hidden lg:flex h-8 w-8"
                            onClick={() => setSidebarOpen(!sidebarOpen)}
                            data-testid="sidebar-toggle"
                        >
                            {sidebarOpen ? <ChevronLeft className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                        </Button>
                    </div>
                </div>

                {/* Role Switcher — only roles the user holds (+ add a role). The strapQ
                    admin console is intentionally never offered here. */}
                <div className={cn("p-4 border-b", !sidebarOpen && "px-2")}>
                    <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                            <button
                                className="w-full flex items-center gap-3 p-3 rounded-sm transition-colors bg-[#0952b5]/10 text-[#0952b5] hover:bg-[#0952b5]/15"
                                data-testid="role-switcher"
                            >
                                <ActiveRoleIcon className="w-5 h-5 flex-shrink-0" />
                                {sidebarOpen && (
                                    <div className="text-left flex-1 min-w-0">
                                        <div className="text-xs font-medium opacity-70">Current Mode</div>
                                        <div className="font-semibold truncate">{ROLE_LABELS[activeRole] || activeRole}</div>
                                    </div>
                                )}
                                {sidebarOpen && <ChevronsUpDown className="w-4 h-4 opacity-60" />}
                            </button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="start" className="w-60">
                            <DropdownMenuLabel>Switch mode</DropdownMenuLabel>
                            {switchableRoles.map((role) => {
                                const Icon = ROLE_ICONS[role] || User;
                                return (
                                    <DropdownMenuItem key={role} onClick={() => handleSwitchRole(role)} data-testid={`switch-role-${role}`}>
                                        <Icon className="w-4 h-4 mr-2" />
                                        <span className="flex-1">{ROLE_LABELS[role] || role}</span>
                                        {role === activeRole && <Check className="w-4 h-4" />}
                                    </DropdownMenuItem>
                                );
                            })}
                            {addableRoles.length > 0 && (
                                <>
                                    <DropdownMenuSeparator />
                                    <DropdownMenuLabel className="text-xs text-muted-foreground">Add a mode</DropdownMenuLabel>
                                    {addableRoles.map(({ role, hint }) => {
                                        const Icon = ROLE_ICONS[role] || User;
                                        return (
                                            <DropdownMenuItem key={role} onClick={() => handleSwitchRole(role)} data-testid={`add-role-${role}`}>
                                                <Icon className="w-4 h-4 mr-2" />
                                                <div className="flex flex-col">
                                                    <span>{ROLE_LABELS[role]}</span>
                                                    <span className="text-xs text-muted-foreground">{hint}</span>
                                                </div>
                                            </DropdownMenuItem>
                                        );
                                    })}
                                </>
                            )}
                        </DropdownMenuContent>
                    </DropdownMenu>
                    {sidebarOpen && <BusinessSwitcherSlot />}
                </div>

                {/* Navigation */}
                <nav className="flex-1 p-4 space-y-1 overflow-y-auto">
                    {navItems.map((item) => {
                        const isActive = location.pathname === item.path;
                        return (
                            <Link
                                key={item.path}
                                to={item.path}
                                className={cn(
                                    "flex items-center gap-3 px-3 py-2.5 rounded-sm transition-colors",
                                    isActive
                                        ? "bg-primary text-primary-foreground"
                                        : "text-muted-foreground hover:bg-accent hover:text-foreground"
                                )}
                                data-testid={`nav-${item.label.toLowerCase().replace(' ', '-')}`}
                            >
                                <item.icon className="w-5 h-5 flex-shrink-0" />
                                {sidebarOpen && <span className="font-medium">{item.label}</span>}
                            </Link>
                        );
                    })}
                </nav>

                {/* User Section */}
                <div className="p-4 border-t">
                    {sidebarOpen ? (
                        <div className="flex items-center gap-3 mb-3">
                            <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center">
                                <Users className="w-5 h-5 text-primary" />
                            </div>
                            <div className="flex-1 min-w-0">
                                <div className="font-medium truncate">{user?.full_name}</div>
                                <div className="text-xs text-muted-foreground truncate">{user?.email}</div>
                            </div>
                        </div>
                    ) : null}
                    <Button
                        variant="ghost"
                        className={cn("w-full justify-start", !sidebarOpen && "justify-center px-0")}
                        onClick={handleLogout}
                        data-testid="logout-btn"
                    >
                        <LogOut className="w-5 h-5" />
                        {sidebarOpen && <span className="ml-2">Sign Out</span>}
                    </Button>
                </div>
            </aside>

            {/* Main Content */}
            <main
                className={cn(
                    "min-h-screen transition-all duration-200",
                    showNotificationPrompt ? "pt-28 lg:pt-12" : "pt-16 lg:pt-0",
                    sidebarOpen ? "lg:pl-64" : "lg:pl-[72px]"
                )}
            >
                <div className="p-6 lg:p-8">
                    {/* Driver Onboarding Banner */}
                    {showDriverOnboarding && (
                        <Link to="/driver/onboarding" className="block mb-6">
                            <div className="bg-gradient-to-r from-violet-500 to-violet-700 text-white rounded-xl p-4 flex items-center justify-between hover:from-violet-600 hover:to-violet-800 transition-all shadow-lg shadow-violet-500/20">
                                <div className="flex items-center gap-3">
                                    <div className="w-10 h-10 bg-white/20 rounded-lg flex items-center justify-center">
                                        <AlertCircle className="w-5 h-5" />
                                    </div>
                                    <div>
                                        <p className="font-semibold">Complete your vehicle profile</p>
                                        <p className="text-sm opacity-80">Add your vehicle details to start accepting delivery jobs</p>
                                    </div>
                                </div>
                                <Badge variant="secondary" className="bg-white/20 text-white border-0 hover:bg-white/30">
                                    Complete Now →
                                </Badge>
                            </div>
                        </Link>
                    )}
                    {children}
                </div>
            </main>
        </div>
    );
};
