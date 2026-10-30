import { useState, useEffect } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { usePushNotifications } from '@/hooks/usePushNotifications';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { 
    Package, 
    LayoutDashboard, 
    Truck, 
    ShoppingCart, 
    Key, 
    Settings,
    LogOut,
    Menu,
    X,
    ChevronLeft,
    ChevronRight,
    Warehouse,
    Users,
    Map,
    Bell,
    BellOff,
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
    AlertCircle
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { toast } from 'sonner';

const merchantNavItems = [
    { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/map', label: 'Asset Map', icon: Map },
    { path: '/orders', label: 'Orders', icon: ShoppingCart },
    { path: '/orders/new', label: 'New Order', icon: Package },
    { path: '/schedules', label: 'Schedules', icon: Calendar },
    { path: '/wallet', label: 'Wallet', icon: Wallet },
    { path: '/price-alerts', label: 'Price Alerts', icon: TrendingDown },
    { path: '/carrier-roster', label: 'Logistics Partners', icon: Truck },
    { path: '/ecommerce', label: 'E-Commerce', icon: ShoppingBag },
    { path: '/verification', label: 'Verification', icon: ShieldCheck },
    { path: '/api-keys', label: 'API Keys', icon: Key },
    { path: '/profile', label: 'Profile', icon: User },
];

const providerNavItems = [
    { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/driver', label: 'Driver App', icon: Truck },
    { path: '/map', label: 'Asset Map', icon: Map },
    { path: '/assets', label: 'My Assets', icon: Warehouse },
    { path: '/fleet', label: 'Fleet', icon: Truck },
    { path: '/orders', label: 'Jobs', icon: ShoppingCart },
    { path: '/schedules/manage', label: 'My Schedules', icon: Calendar },
    { path: '/wallet', label: 'Wallet', icon: Wallet },
    { path: '/verification', label: 'Verification', icon: ShieldCheck },
    { path: '/partner-onboarding', label: 'Become Partner', icon: Building2 },
    { path: '/profile', label: 'Profile', icon: User },
];

const driverNavItems = [
    { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/driver', label: 'Available Jobs', icon: Truck },
    { path: '/orders', label: 'My Jobs', icon: ShoppingCart },
    { path: '/wallet', label: 'Earnings', icon: Wallet },
    { path: '/driver/onboarding', label: 'My Vehicle', icon: Bike },
    { path: '/verification', label: 'Verification', icon: ShieldCheck },
    { path: '/profile', label: 'Profile', icon: User },
];

const basicNavItems = [
    { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/orders', label: 'My Packages', icon: Package },
    { path: '/schedules', label: 'Schedules', icon: Calendar },
    { path: '/profile', label: 'Profile', icon: User },
];

export const DashboardLayout = ({ children }) => {
    const { user, logout, switchRole, isMerchant } = useAuth();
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
    const navItems = navItemsMap[activeRole] || merchantNavItems;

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

    const handleLogout = () => {
        logout();
        navigate('/');
    };

    const handleSwitchRole = async () => {
        await switchRole();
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
                    {pushSupported && (
                        <Button 
                            variant="ghost" 
                            size="icon" 
                            onClick={toggleNotifications}
                            disabled={pushLoading}
                            data-testid="mobile-notification-toggle"
                        >
                            {pushSubscribed ? (
                                <Bell className="w-5 h-5 text-emerald-600" />
                            ) : (
                                <BellOff className="w-5 h-5 text-muted-foreground" />
                            )}
                        </Button>
                    )}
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
                        {pushSupported && sidebarOpen && (
                            <Button 
                                variant="ghost" 
                                size="icon" 
                                className="hidden lg:flex h-8 w-8"
                                onClick={toggleNotifications}
                                disabled={pushLoading}
                                title={pushSubscribed ? 'Notifications enabled' : 'Enable notifications'}
                                data-testid="desktop-notification-toggle"
                            >
                                {pushSubscribed ? (
                                    <Bell className="w-4 h-4 text-emerald-600" />
                                ) : (
                                    <BellOff className="w-4 h-4 text-muted-foreground" />
                                )}
                            </Button>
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

                {/* Role Switcher */}
                <div className={cn("p-4 border-b", !sidebarOpen && "px-2")}>
                    <button
                        onClick={handleSwitchRole}
                        className={cn(
                            "w-full flex items-center gap-3 p-3 rounded-sm transition-colors",
                            isMerchant ? "bg-[#0952b5]/10 text-[#0952b5]" : "bg-emerald-50 text-emerald-700"
                        )}
                        data-testid="role-switcher"
                    >
                        {isMerchant ? (
                            <ShoppingCart className="w-5 h-5 flex-shrink-0" />
                        ) : (
                            <Warehouse className="w-5 h-5 flex-shrink-0" />
                        )}
                        {sidebarOpen && (
                            <div className="text-left">
                                <div className="text-xs font-medium opacity-70">Current Mode</div>
                                <div className="font-semibold">{isMerchant ? 'Merchant' : 'Provider'}</div>
                            </div>
                        )}
                    </button>
                    {sidebarOpen && (
                        <p className="text-xs text-muted-foreground mt-2 px-1">
                            Click to switch to {isMerchant ? 'Provider' : 'Merchant'} mode
                        </p>
                    )}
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
                    {user?.active_role === 'admin' && (
                        <Link
                            to="/admin"
                            className={cn(
                                "flex items-center gap-3 px-3 py-2 rounded-sm mb-1 text-primary font-medium hover:bg-primary/10 transition-colors",
                                !sidebarOpen && "justify-center px-0"
                            )}
                        >
                            <Settings className="w-5 h-5 flex-shrink-0" />
                            {sidebarOpen && <span>Admin Panel</span>}
                        </Link>
                    )}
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
