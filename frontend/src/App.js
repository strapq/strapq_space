import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";

// Pages
import LandingPage from "@/pages/LandingPage";
import LoginPage from "@/pages/LoginPage";
import RegisterPage from "@/pages/RegisterPage";
import DashboardPage from "@/pages/DashboardPage";
import AssetsPage from "@/pages/AssetsPage";
import OrdersPage from "@/pages/OrdersPage";
import NewOrderPage from "@/pages/NewOrderPage";
import APIKeysPage from "@/pages/APIKeysPage";
import CarrierRosterPage from "@/pages/CarrierRosterPage";
import PartnerOnboardingPage from "@/pages/PartnerOnboardingPage";
import PriceAlertsPage from "@/pages/PriceAlertsPage";
import TrackingPage from "@/pages/TrackingPage";
import MapPage from "@/pages/MapPage";
import PaymentCallbackPage from "@/pages/PaymentCallbackPage";
import DriverAppPage from "@/pages/DriverAppPage";
import DriverOnboardingPage from "@/pages/DriverOnboardingPage";
import FleetPage from "@/pages/FleetPage";
import WalletPage from "@/pages/WalletPage";
import VerificationPage from "@/pages/VerificationPage";
import EcommerceIntegrationsPage from "@/pages/EcommerceIntegrationsPage";
import ProfilePage from "@/pages/ProfilePage";
import SchedulesPage from "@/pages/SchedulesPage";
import ManageSchedulesPage from "@/pages/ManageSchedulesPage";
import BusinessPage from "@/pages/BusinessPage";
import DevelopersPage from "@/pages/DevelopersPage";
import ConfirmPage from "@/pages/ConfirmPage";
import OrderRedirectPage from "@/pages/OrderRedirectPage";
import WalletCallbackPage from "@/pages/WalletCallbackPage";

// Admin Pages
import AdminOverviewPage from "@/pages/admin/AdminOverviewPage";
import AdminUsersPage from "@/pages/admin/AdminUsersPage";
import AdminOrdersPage from "@/pages/admin/AdminOrdersPage";
import AdminFinancePage from "@/pages/admin/AdminFinancePage";
import AdminVerificationsPage from "@/pages/admin/AdminVerificationsPage";
import AdminSettlementsPage from "@/pages/admin/AdminSettlementsPage";

// Protected Route Component
const ProtectedRoute = ({ children }) => {
    const { isAuthenticated, loading } = useAuth();
    
    if (loading) {
        return (
            <div className="min-h-screen flex items-center justify-center bg-background">
                <div className="animate-pulse text-muted-foreground">Loading...</div>
            </div>
        );
    }
    
    if (!isAuthenticated) {
        return <Navigate to="/login" replace />;
    }
    
    return children;
};

// Admin Route - requires admin role
const AdminRoute = ({ children }) => {
    const { isAuthenticated, user, loading } = useAuth();
    
    if (loading) {
        return (
            <div className="min-h-screen flex items-center justify-center bg-background">
                <div className="animate-pulse text-muted-foreground">Loading...</div>
            </div>
        );
    }
    
    if (!isAuthenticated) {
        return <Navigate to="/login" replace />;
    }
    
    if (!user?.roles?.includes('admin')) {
        return <Navigate to="/dashboard" replace />;
    }
    
    return children;
};

// Public Route (redirect to dashboard if authenticated)
const PublicRoute = ({ children }) => {
    const { isAuthenticated, loading } = useAuth();
    
    if (loading) {
        return (
            <div className="min-h-screen flex items-center justify-center bg-background">
                <div className="animate-pulse text-muted-foreground">Loading...</div>
            </div>
        );
    }
    
    if (isAuthenticated) {
        return <Navigate to="/dashboard" replace />;
    }
    
    return children;
};

function AppRoutes() {
    return (
        <Routes>
            {/* Public Routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<PublicRoute><LoginPage /></PublicRoute>} />
            <Route path="/register" element={<PublicRoute><RegisterPage /></PublicRoute>} />
            <Route path="/track/:trackingCode" element={<TrackingPage />} />
            <Route path="/biz/:slug" element={<BusinessPage />} />
            <Route path="/developers" element={<DevelopersPage />} />
            <Route path="/confirm/:token" element={<ConfirmPage />} />
            
            {/* Protected Routes */}
            <Route path="/dashboard" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
            <Route path="/assets" element={<ProtectedRoute><AssetsPage /></ProtectedRoute>} />
            <Route path="/orders" element={<ProtectedRoute><OrdersPage /></ProtectedRoute>} />
            <Route path="/orders/new" element={<ProtectedRoute><NewOrderPage /></ProtectedRoute>} />
            <Route path="/orders/:orderId" element={<ProtectedRoute><OrderRedirectPage /></ProtectedRoute>} />
            <Route path="/api-keys" element={<ProtectedRoute><APIKeysPage /></ProtectedRoute>} />
            <Route path="/carrier-roster" element={<ProtectedRoute><CarrierRosterPage /></ProtectedRoute>} />
            <Route path="/partner-onboarding" element={<ProtectedRoute><PartnerOnboardingPage /></ProtectedRoute>} />
            <Route path="/price-alerts" element={<ProtectedRoute><PriceAlertsPage /></ProtectedRoute>} />
            <Route path="/map" element={<ProtectedRoute><MapPage /></ProtectedRoute>} />
            <Route path="/payment/callback" element={<ProtectedRoute><PaymentCallbackPage /></ProtectedRoute>} />
            <Route path="/driver" element={<ProtectedRoute><DriverAppPage /></ProtectedRoute>} />
            <Route path="/driver/onboarding" element={<ProtectedRoute><DriverOnboardingPage /></ProtectedRoute>} />
            <Route path="/fleet" element={<ProtectedRoute><FleetPage /></ProtectedRoute>} />
            <Route path="/wallet" element={<ProtectedRoute><WalletPage /></ProtectedRoute>} />
            <Route path="/wallet/callback" element={<ProtectedRoute><WalletCallbackPage /></ProtectedRoute>} />
            <Route path="/verification" element={<ProtectedRoute><VerificationPage /></ProtectedRoute>} />
            <Route path="/ecommerce" element={<ProtectedRoute><EcommerceIntegrationsPage /></ProtectedRoute>} />
            <Route path="/profile" element={<ProtectedRoute><ProfilePage /></ProtectedRoute>} />
            <Route path="/schedules" element={<ProtectedRoute><SchedulesPage /></ProtectedRoute>} />
            <Route path="/schedules/manage" element={<ProtectedRoute><ManageSchedulesPage /></ProtectedRoute>} />
            
            {/* Admin Routes — requires admin role */}
            <Route path="/admin" element={<AdminRoute><AdminOverviewPage /></AdminRoute>} />
            <Route path="/admin/users" element={<AdminRoute><AdminUsersPage /></AdminRoute>} />
            <Route path="/admin/orders" element={<AdminRoute><AdminOrdersPage /></AdminRoute>} />
            <Route path="/admin/finance" element={<AdminRoute><AdminFinancePage /></AdminRoute>} />
            <Route path="/admin/verifications" element={<AdminRoute><AdminVerificationsPage /></AdminRoute>} />
            <Route path="/admin/settlements" element={<AdminRoute><AdminSettlementsPage /></AdminRoute>} />
            
            {/* Catch all */}
            <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
    );
}

function App() {
    const AppContent = () => {
        const { user } = useAuth();
        return (
            <div className="App" data-role={user?.active_role || 'merchant'}>
                <AppRoutes />
                <Toaster position="top-right" richColors />
            </div>
        );
    };

    return (
        <AuthProvider>
            <BrowserRouter>
                <AppContent />
            </BrowserRouter>
        </AuthProvider>
    );
}

export default App;
