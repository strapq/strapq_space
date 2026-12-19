import "@/App.css";
import { useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { Analytics } from "@vercel/analytics/react";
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
import SupportPage from "@/pages/SupportPage";
import RecipientTrackerPage from "@/pages/RecipientTrackerPage";
import EcommerceIntegrationsPage from "@/pages/EcommerceIntegrationsPage";
import ProfilePage from "@/pages/ProfilePage";
import SchedulesPage from "@/pages/SchedulesPage";
import ManageSchedulesPage from "@/pages/ManageSchedulesPage";
import { afterLoginPath, loginTo } from "@/lib/nextPath";
import { useFeatures } from "@/hooks/usePublicConfig";
import ComingSoonPage from "@/pages/ComingSoonPage";
import BulkDispatchPage from "@/pages/BulkDispatchPage";
import StoresPage from "@/pages/StoresPage";
import TeamPage from "@/pages/TeamPage";
import { ForgotPasswordPage, ResetPasswordPage } from "@/pages/PasswordResetPages";
import TeamInvitePage from "@/pages/TeamInvitePage";
import { PermissionsProvider } from "@/hooks/usePermissions";
import BusinessPage from "@/pages/BusinessPage";
import DevelopersPage from "@/pages/DevelopersPage";
import ConfirmPage from "@/pages/ConfirmPage";
import OrderRedirectPage from "@/pages/OrderRedirectPage";
import WalletCallbackPage from "@/pages/WalletCallbackPage";
import JoinFleetPage from "@/pages/JoinFleetPage";
import StorageListingsPage from "@/pages/StorageListingsPage";
import StorageRequestsPage from "@/pages/StorageRequestsPage";
import StorageBrowsePage from "@/pages/StorageBrowsePage";
import MyDriversPage from "@/pages/MyDriversPage";
import NotificationsPage from "@/pages/NotificationsPage";
import ReturnTripsPage from "@/pages/ReturnTripsPage";
import BusinessDirectoryPage from "@/pages/BusinessDirectoryPage";

// Admin Pages
import AdminOverviewPage from "@/pages/admin/AdminOverviewPage";
import AdminUsersPage from "@/pages/admin/AdminUsersPage";
import AdminOrdersPage from "@/pages/admin/AdminOrdersPage";
import AdminFinancePage from "@/pages/admin/AdminFinancePage";
import AdminVerificationsPage from "@/pages/admin/AdminVerificationsPage";
import AdminSettlementsPage from "@/pages/admin/AdminSettlementsPage";
import AdminStorageListingsPage from "@/pages/admin/AdminStorageListingsPage";
import AdminIssuesPage from "@/pages/admin/AdminIssuesPage";
import AdminAuditLogPage from "@/pages/admin/AdminAuditLogPage";
import AdminAdminsPage from "@/pages/admin/AdminAdminsPage";

// Protected Route Component
const ProtectedRoute = ({ children }) => {
    const { isAuthenticated, loading } = useAuth();
    const location = useLocation();

    if (loading) {
        return (
            <div className="min-h-screen flex items-center justify-center bg-background">
                <div className="animate-pulse text-muted-foreground">Loading...</div>
            </div>
        );
    }

    if (!isAuthenticated) {
        // Come back here after logging in
        return <Navigate to={loginTo(location.pathname + location.search)} replace />;
    }

    return children;
};

// Launch-phase gate: Phase 2 pages (logistics providers, storage, fleet) show
// "coming soon" until their feature flag is switched on in the backend.
const FeatureRoute = ({ feature, children }) => {
    const features = useFeatures();
    if (!features[feature]) {
        return <ProtectedRoute><ComingSoonPage feature={feature} /></ProtectedRoute>;
    }
    return <ProtectedRoute>{children}</ProtectedRoute>;
};

// Drivers live in the driver app; everyone else gets the dashboard
const DashboardRoute = () => {
    const { user } = useAuth();
    const features = useFeatures();
    if (user?.active_role === 'driver') {
        return <Navigate to={user?.driver_onboarding_complete ? '/driver' : '/driver/onboarding'} replace />;
    }
    // Storage-only providers (transport providers join in Phase 2) start on their listings
    if (user?.active_role === 'provider' && !features.providers && features.storage_listings) {
        return <Navigate to="/storage/listings" replace />;
    }
    return <DashboardPage />;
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
        return <Navigate to={afterLoginPath()} replace />;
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
            <Route path="/forgot-password" element={<PublicRoute><ForgotPasswordPage /></PublicRoute>} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/join-fleet" element={<FeatureRoute feature="fleet"><JoinFleetPage /></FeatureRoute>} />
            <Route path="/track/:trackingCode" element={<TrackingPage />} />
            <Route path="/biz/:slug" element={<BusinessPage />} />
            <Route path="/developers" element={<DevelopersPage />} />
            <Route path="/confirm/:token" element={<ConfirmPage />} />
            <Route path="/r/:token" element={<RecipientTrackerPage />} />

            {/* Protected Routes */}
            <Route path="/dashboard" element={<ProtectedRoute><DashboardRoute /></ProtectedRoute>} />
            <Route path="/assets" element={<FeatureRoute feature="fleet"><AssetsPage /></FeatureRoute>} />
            <Route path="/orders" element={<ProtectedRoute><OrdersPage /></ProtectedRoute>} />
            <Route path="/my-drivers" element={<ProtectedRoute><MyDriversPage /></ProtectedRoute>} />
            <Route path="/notifications" element={<ProtectedRoute><NotificationsPage /></ProtectedRoute>} />
            <Route path="/return-trips" element={<ProtectedRoute><ReturnTripsPage /></ProtectedRoute>} />
            <Route path="/businesses" element={<ProtectedRoute><BusinessDirectoryPage /></ProtectedRoute>} />
            <Route path="/support" element={<ProtectedRoute><SupportPage /></ProtectedRoute>} />
            <Route path="/orders/new" element={<ProtectedRoute><NewOrderPage /></ProtectedRoute>} />
            <Route path="/orders/bulk" element={<ProtectedRoute><BulkDispatchPage /></ProtectedRoute>} />
            <Route path="/stores" element={<ProtectedRoute><StoresPage /></ProtectedRoute>} />
            <Route path="/team" element={<ProtectedRoute><TeamPage /></ProtectedRoute>} />
            {/* Handles both logged-in and logged-out visitors itself */}
            <Route path="/team/invite/:token" element={<TeamInvitePage />} />
            <Route path="/orders/:orderId" element={<ProtectedRoute><OrderRedirectPage /></ProtectedRoute>} />
            <Route path="/api-keys" element={<ProtectedRoute><APIKeysPage /></ProtectedRoute>} />
            <Route path="/carrier-roster" element={<FeatureRoute feature="providers"><CarrierRosterPage /></FeatureRoute>} />
            <Route path="/partner-onboarding" element={<FeatureRoute feature="providers"><PartnerOnboardingPage /></FeatureRoute>} />
            <Route path="/storage" element={<FeatureRoute feature="storage_listings"><StorageBrowsePage /></FeatureRoute>} />
            <Route path="/storage/my-requests" element={<FeatureRoute feature="storage_listings"><StorageBrowsePage /></FeatureRoute>} />
            <Route path="/storage/listings" element={<FeatureRoute feature="storage_listings"><StorageListingsPage /></FeatureRoute>} />
            <Route path="/storage/requests" element={<FeatureRoute feature="storage_listings"><StorageRequestsPage /></FeatureRoute>} />
            <Route path="/price-alerts" element={<FeatureRoute feature="storage"><PriceAlertsPage /></FeatureRoute>} />
            <Route path="/map" element={<FeatureRoute feature="fleet"><MapPage /></FeatureRoute>} />
            <Route path="/payment/callback" element={<ProtectedRoute><PaymentCallbackPage /></ProtectedRoute>} />
            <Route path="/driver" element={<ProtectedRoute><DriverAppPage /></ProtectedRoute>} />
            <Route path="/driver/onboarding" element={<ProtectedRoute><DriverOnboardingPage /></ProtectedRoute>} />
            <Route path="/fleet" element={<FeatureRoute feature="fleet"><FleetPage /></FeatureRoute>} />
            <Route path="/wallet" element={<ProtectedRoute><WalletPage /></ProtectedRoute>} />
            <Route path="/wallet/callback" element={<ProtectedRoute><WalletCallbackPage /></ProtectedRoute>} />
            <Route path="/verification" element={<ProtectedRoute><VerificationPage /></ProtectedRoute>} />
            <Route path="/ecommerce" element={<ProtectedRoute><EcommerceIntegrationsPage /></ProtectedRoute>} />
            <Route path="/profile" element={<ProtectedRoute><ProfilePage /></ProtectedRoute>} />
            <Route path="/schedules" element={<FeatureRoute feature="providers"><SchedulesPage /></FeatureRoute>} />
            <Route path="/schedules/manage" element={<FeatureRoute feature="providers"><ManageSchedulesPage /></FeatureRoute>} />

            {/* Admin Routes — requires admin role. Intentionally not linked from anywhere in the UI. */}
            <Route path="/admin" element={<AdminRoute><AdminOverviewPage /></AdminRoute>} />
            <Route path="/admin/users" element={<AdminRoute><AdminUsersPage /></AdminRoute>} />
            <Route path="/admin/orders" element={<AdminRoute><AdminOrdersPage /></AdminRoute>} />
            <Route path="/admin/finance" element={<AdminRoute><AdminFinancePage /></AdminRoute>} />
            <Route path="/admin/verifications" element={<AdminRoute><AdminVerificationsPage /></AdminRoute>} />
            <Route path="/admin/settlements" element={<AdminRoute><AdminSettlementsPage /></AdminRoute>} />
            <Route path="/admin/storage-listings" element={<AdminRoute><AdminStorageListingsPage /></AdminRoute>} />
            <Route path="/admin/issues" element={<AdminRoute><AdminIssuesPage /></AdminRoute>} />
            <Route path="/admin/activity" element={<AdminRoute><AdminAuditLogPage /></AdminRoute>} />
            <Route path="/admin/admins" element={<AdminRoute><AdminAdminsPage /></AdminRoute>} />

            {/* Catch all */}
            <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
    );
}

function App() {
    // Wake the API as soon as the site opens (Render free tier sleeps after ~15 min idle and
    // takes 30–60 s to boot). By the time the user submits a form, the server is usually up.
    useEffect(() => {
        const base = process.env.REACT_APP_BACKEND_URL;
        if (base) fetch(`${base}/api/health`, { method: 'GET', mode: 'cors', cache: 'no-store' }).catch(() => { });
    }, []);

    const AppContent = () => {
        const { user } = useAuth();
        return (
            <div className="App" data-role={user?.active_role || 'merchant'}>
                <AppRoutes />
                <Toaster position="top-right" richColors />
                <Analytics />
            </div>
        );
    };

    return (
        <AuthProvider>
            <PermissionsProvider>
                <BrowserRouter>
                    <AppContent />
                </BrowserRouter>
            </PermissionsProvider>
        </AuthProvider>
    );
}

export default App;
