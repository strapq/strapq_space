import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
    LayoutDashboard, Users, ShoppingCart, Wallet,
    ShieldCheck, Clock, FileWarning, LogOut,
    Menu, X, ChevronLeft, Package, Settings,
    BarChart3, Warehouse, LifeBuoy, History, UserCog
} from 'lucide-react';
import { cn } from '@/lib/utils';

const adminNavItems = [
    { path: '/admin', label: 'Overview', icon: LayoutDashboard, exact: true },
    { path: '/admin/users', label: 'Users', icon: Users },
    { path: '/admin/orders', label: 'Orders', icon: ShoppingCart },
    { path: '/admin/finance', label: 'Finance', icon: Wallet },
    { path: '/admin/verifications', label: 'Verifications', icon: ShieldCheck },
    { path: '/admin/storage-listings', label: 'Storage listings', icon: Warehouse },
    { path: '/admin/settlements', label: 'Settlements', icon: Clock },
    { path: '/admin/issues', label: 'Issue desk', icon: LifeBuoy },
    { path: '/admin/activity', label: 'Activity log', icon: History },
    { path: '/admin/admins', label: 'Admin team', icon: UserCog, superOnly: true },
];

export function AdminLayout({ children }) {
    const { user, logout } = useAuth();
    const [sidebarOpen, setSidebarOpen] = useState(true);
    const [mobileOpen, setMobileOpen] = useState(false);
    const location = useLocation();
    const navigate = useNavigate();

    const isActive = (item) => {
        if (item.exact) return location.pathname === item.path;
        return location.pathname.startsWith(item.path);
    };

    const SidebarContent = () => (
        <div className="flex flex-col h-full">
            {/* Logo */}
            <div className="px-4 py-5 border-b border-white/10">
                <Link to="/admin" className="flex items-center gap-3">
                    <div className="w-9 h-9 bg-white rounded-lg flex items-center justify-center shadow-sm">
                        <Package className="w-5 h-5 text-primary" />
                    </div>
                    {sidebarOpen && (
                        <div>
                            <span className="font-heading font-bold text-white text-lg tracking-tight">strapQ</span>
                            <Badge className="ml-2 bg-white/20 text-white text-[9px] px-1.5 py-0 border-0 hover:bg-white/20">
                                Admin
                            </Badge>
                        </div>
                    )}
                </Link>
            </div>

            {/* Navigation */}
            <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
                {adminNavItems.filter((item) => !item.superOnly || user?.roles?.includes('super_admin')).map((item) => {
                    const Icon = item.icon;
                    const active = isActive(item);
                    return (
                        <Link
                            key={item.path}
                            to={item.path}
                            onClick={() => setMobileOpen(false)}
                            className={cn(
                                'flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-150',
                                active
                                    ? 'bg-white text-primary shadow-sm'
                                    : 'text-white/70 hover:bg-white/10 hover:text-white'
                            )}
                        >
                            <Icon className={cn('w-5 h-5 shrink-0', active ? 'text-primary' : '')} />
                            {sidebarOpen && <span>{item.label}</span>}
                        </Link>
                    );
                })}
            </nav>

            {/* Footer */}
            <div className="px-3 py-4 border-t border-white/10 space-y-2">
                <Link
                    to="/dashboard"
                    className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm text-white/60 hover:bg-white/10 hover:text-white transition-colors"
                >
                    <BarChart3 className="w-5 h-5 shrink-0" />
                    {sidebarOpen && <span>Back to App</span>}
                </Link>
                <button
                    onClick={() => { logout(); navigate('/login'); }}
                    className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm text-white/60 hover:bg-white/10 hover:text-white transition-colors w-full"
                >
                    <LogOut className="w-5 h-5 shrink-0" />
                    {sidebarOpen && <span>Sign Out</span>}
                </button>
            </div>
        </div>
    );

    return (
        <div className="min-h-screen bg-background flex">
            {/* Desktop Sidebar */}
            <aside
                className={cn(
                    'hidden lg:flex flex-col fixed inset-y-0 left-0 z-30 bg-primary transition-all duration-200',
                    sidebarOpen ? 'w-60' : 'w-[68px]'
                )}
            >
                <SidebarContent />
                <button
                    onClick={() => setSidebarOpen(!sidebarOpen)}
                    className="absolute -right-3 top-8 w-6 h-6 bg-primary border-2 border-background rounded-full flex items-center justify-center text-white hover:bg-primary/90 z-40"
                >
                    <ChevronLeft className={cn('w-3 h-3 transition-transform', !sidebarOpen && 'rotate-180')} />
                </button>
            </aside>

            {/* Mobile Overlay */}
            {mobileOpen && (
                <div className="fixed inset-0 z-40 lg:hidden">
                    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
                    <aside className="fixed inset-y-0 left-0 w-60 bg-primary z-50">
                        <SidebarContent />
                    </aside>
                </div>
            )}

            {/* Main Content */}
            <main className={cn(
                'flex-1 transition-all duration-200',
                sidebarOpen ? 'lg:ml-60' : 'lg:ml-[68px]'
            )}>
                {/* Top Bar */}
                <header className="sticky top-0 z-20 bg-white border-b border-border px-4 lg:px-6 h-14 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                        <button
                            onClick={() => setMobileOpen(true)}
                            className="lg:hidden p-1.5 hover:bg-muted rounded-md"
                        >
                            <Menu className="w-5 h-5" />
                        </button>
                        <h2 className="font-medium text-sm text-muted-foreground hidden sm:block">
                            Admin Dashboard
                        </h2>
                    </div>
                    <div className="flex items-center gap-3">
                        <span className="text-sm text-muted-foreground">{user?.full_name}</span>
                        <div className="w-8 h-8 bg-primary rounded-full flex items-center justify-center text-white text-xs font-bold">
                            {user?.full_name?.charAt(0)?.toUpperCase() || 'A'}
                        </div>
                    </div>
                </header>

                {/* Page Content */}
                <div className="p-4 lg:p-6">
                    {children}
                </div>
            </main>
        </div>
    );
}
