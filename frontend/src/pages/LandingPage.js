import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Button } from '@/components/ui/button';
import { 
    Truck, 
    Warehouse, 
    Bike, 
    Package, 
    ArrowRight, 
    Shield, 
    Globe,
    ChevronRight,
    CheckCircle2,
    BarChart3,
    BrainCircuit,
    QrCode,
    MapPin,
    Handshake,
    Star,
    Lock,
    Sparkles,
    Code2,
    Webhook,
    Zap,
    Building2,
    Thermometer,
    Key,
    Terminal,
} from 'lucide-react';

const fadeInUp = {
    initial: { opacity: 0, y: 20 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: 0.5 }
};

const staggerContainer = {
    animate: {
        transition: {
            staggerChildren: 0.1
        }
    }
};

export default function LandingPage() {
    return (
        <div className="min-h-screen bg-background">
            {/* Navigation */}
            <nav className="fixed top-0 left-0 right-0 z-50 glass border-b border-border/50">
                <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
                    <Link to="/" className="flex items-center gap-2" data-testid="nav-logo">
                        <img src="/strapq-logo.png" alt="strapQ" className="w-8 h-8 object-contain" />
                        <span className="font-heading font-bold text-xl tracking-tight text-[#0952b5]">strapQ</span>
                    </Link>
                    
                    <div className="hidden md:flex items-center gap-8">
                        <a href="#infrastructure" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Infrastructure</a>
                        <a href="#how-it-works" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">How it Works</a>
                        <a href="#use-cases" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Use Cases</a>
                        <Link to="/developers" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Developers</Link>
                    </div>
                    
                    <div className="flex items-center gap-3">
                        <Link to="/login">
                            <Button variant="ghost" size="sm" data-testid="nav-login-btn">Sign In</Button>
                        </Link>
                        <Link to="/register">
                            <Button size="sm" className="rounded-sm" data-testid="nav-register-btn">
                                Get Started <ArrowRight className="w-4 h-4 ml-1" />
                            </Button>
                        </Link>
                    </div>
                </div>
            </nav>

            {/* Hero Section */}
            <section className="landing-hero pt-32 pb-20 px-6">
                <div className="max-w-7xl mx-auto">
                    <motion.div 
                        className="grid lg:grid-cols-2 gap-16 items-center"
                        initial="initial"
                        animate="animate"
                        variants={staggerContainer}
                    >
                        <div>
                            <motion.div variants={fadeInUp} className="inline-flex items-center gap-2 px-3 py-1.5 bg-secondary rounded-full text-sm font-medium mb-6">
                                <Sparkles className="w-4 h-4 text-amber-500" />
                                Digital infrastructure for logistics
                            </motion.div>
                            
                            <motion.h1 
                                variants={fadeInUp}
                                className="font-heading font-black text-4xl sm:text-5xl lg:text-6xl leading-tight mb-6"
                            >
                                The logistics
                                <br />
                                <span className="text-muted-foreground">backbone for</span>
                                <br />
                                every business.
                            </motion.h1>
                            
                            <motion.p 
                                variants={fadeInUp}
                                className="text-lg text-muted-foreground mb-8 max-w-lg"
                            >
                                Ship, store, and track through one platform. Connect your e-commerce store, 
                                ERP, or custom app to a network of verified carriers, warehouses, and cold chain 
                                infrastructure across Nigeria — via dashboard or API.
                            </motion.p>
                            
                            <motion.div variants={fadeInUp} className="flex flex-col sm:flex-row gap-4">
                                <Link to="/register">
                                    <Button size="lg" className="w-full sm:w-auto rounded-sm h-12 px-6" data-testid="hero-cta-btn">
                                        Start Building <ArrowRight className="w-5 h-5 ml-2" />
                                    </Button>
                                </Link>
                                <Link to="/developers">
                                    <Button variant="outline" size="lg" className="w-full sm:w-auto rounded-sm h-12 px-6" data-testid="hero-dev-btn">
                                        <Terminal className="w-4 h-4 mr-2" />
                                        View API Docs
                                    </Button>
                                </Link>
                            </motion.div>
                            
                            <motion.div variants={fadeInUp} className="flex items-center gap-6 mt-10 pt-10 border-t">
                                <div className="flex items-center gap-2">
                                    <Shield className="w-5 h-5 text-emerald-600" />
                                    <span className="text-sm text-muted-foreground">Verified Carriers</span>
                                </div>
                                <div className="w-px h-6 bg-border"></div>
                                <div className="flex items-center gap-2">
                                    <Code2 className="w-5 h-5 text-blue-600" />
                                    <span className="text-sm text-muted-foreground">REST API</span>
                                </div>
                                <div className="w-px h-6 bg-border"></div>
                                <div className="flex items-center gap-2">
                                    <Webhook className="w-5 h-5 text-amber-600" />
                                    <span className="text-sm text-muted-foreground">Real-Time Webhooks</span>
                                </div>
                            </motion.div>
                        </div>
                        
                        <motion.div variants={fadeInUp} className="relative">
                            <div className="aspect-square relative">
                                <img 
                                    src="https://images.unsplash.com/photo-1601912552080-0fb89fd08042?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1MDZ8MHwxfHNlYXJjaHwyfHxtb2Rlcm4lMjBsb2dpc3RpY3MlMjB3YXJlaG91c2UlMjBkcm9uZSUyMGRlbGl2ZXJ5JTIwdHJ1Y2t8ZW58MHx8fHwxNzc0MDIwNzA5fDA&ixlib=rb-4.1.0&q=85"
                                    alt="Logistics infrastructure"
                                    className="w-full h-full object-cover rounded-sm shadow-2xl"
                                />
                                
                                {/* Floating cards */}
                                <div className="absolute -left-6 top-1/4 glass rounded-sm p-4 shadow-xl animate-slide-up">
                                    <div className="flex items-center gap-3">
                                        <div className="w-10 h-10 rounded-sm bg-emerald-100 flex items-center justify-center">
                                            <MapPin className="w-5 h-5 text-emerald-600" />
                                        </div>
                                        <div>
                                            <div className="text-xs text-muted-foreground">Auto-Matched</div>
                                            <div className="font-semibold">3 Carriers Found</div>
                                        </div>
                                    </div>
                                </div>
                                
                                <div className="absolute -right-6 bottom-1/4 glass rounded-sm p-4 shadow-xl animate-slide-up" style={{ animationDelay: '0.2s' }}>
                                    <div className="flex items-center gap-3">
                                        <div className="w-10 h-10 rounded-sm bg-blue-100 flex items-center justify-center">
                                            <Key className="w-5 h-5 text-blue-600" />
                                        </div>
                                        <div>
                                            <div className="text-xs text-muted-foreground">API Call</div>
                                            <div className="font-semibold font-mono text-sm">POST /v1/shipments</div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </motion.div>
                    </motion.div>
                </div>
            </section>

            {/* Infrastructure Section */}
            <section id="infrastructure" className="py-24 px-6 bg-secondary/30">
                <div className="max-w-7xl mx-auto">
                    <div className="text-center mb-16">
                        <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">The Infrastructure Layer</h2>
                        <p className="text-muted-foreground max-w-2xl mx-auto">
                            Everything a business needs to move and store goods — available as a platform and a programmable API.
                        </p>
                    </div>
                    
                    <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
                        {[
                            { icon: BrainCircuit, title: 'AI-Powered Matching', desc: 'Our scoring engine finds the optimal carrier by proximity, rating, trust tier, and completion rate. Top matches notified simultaneously.', color: 'text-purple-600', bg: 'bg-purple-100' },
                            { icon: Code2, title: 'Programmable API', desc: 'Create shipments, get rate quotes, and track deliveries with a REST API. Scoped API keys, webhooks, and consistent JSON responses.', color: 'text-blue-600', bg: 'bg-blue-100' },
                            { icon: QrCode, title: 'QR Handoff Verification', desc: 'Cryptographic QR codes for pickup and delivery confirmation. Tamper-proof proof of delivery built into every shipment.', color: 'text-emerald-600', bg: 'bg-emerald-100' },
                            { icon: MapPin, title: 'Real-Time GPS Tracking', desc: 'Phase-based tracking with live location, ETA, and speed. Embed tracking in your app or push updates via webhooks.', color: 'text-red-600', bg: 'bg-red-100' },
                            { icon: Thermometer, title: 'Cold Chain & IoT', desc: 'Temperature, humidity, and door sensors for cold storage. Automated alerts when thresholds are breached. Full audit trail.', color: 'text-cyan-600', bg: 'bg-cyan-100' },
                            { icon: Globe, title: 'Platform Integrations', desc: 'Connect Shopify, WooCommerce, or any platform. Orders flow into strapQ automatically. Live delivery rates at checkout.', color: 'text-amber-600', bg: 'bg-amber-100' },
                        ].map((item, i) => (
                            <div key={i} className="bg-card border rounded-sm p-6 card-interactive">
                                <div className={`w-11 h-11 rounded-sm ${item.bg} flex items-center justify-center mb-4`}>
                                    <item.icon className={`w-5 h-5 ${item.color}`} />
                                </div>
                                <h3 className="font-heading font-bold text-base mb-2">{item.title}</h3>
                                <p className="text-sm text-muted-foreground leading-relaxed">{item.desc}</p>
                            </div>
                        ))}
                    </div>
                </div>
            </section>

            {/* Two Modes Section */}
            <section className="py-24 px-6">
                <div className="max-w-7xl mx-auto">
                    <div className="text-center mb-16">
                        <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">Use the Dashboard. Or the API. Or Both.</h2>
                        <p className="text-muted-foreground max-w-2xl mx-auto">
                            Manage your logistics through a visual dashboard or integrate programmatically. Switch roles instantly — no separate accounts.
                        </p>
                    </div>
                    
                    <div className="grid md:grid-cols-2 gap-8">
                        <div className="bg-card rounded-sm p-8 border shadow-sm">
                            <div className="w-12 h-12 rounded-sm bg-blue-100 flex items-center justify-center mb-6">
                                <Package className="w-6 h-6 text-blue-600" />
                            </div>
                            <h3 className="font-heading font-bold text-xl mb-2">For Businesses & Platforms</h3>
                            <p className="text-muted-foreground mb-6">"I need to move or store goods at scale"</p>
                            <ul className="space-y-3">
                                {[
                                    'Auto-dispatch to nearest verified carriers',
                                    'Book warehouses & cold storage by the slot',
                                    'GPS tracking with proof-of-delivery built in',
                                    'Connect your e-commerce store or ERP',
                                    'Programmable API with webhooks',
                                    'Rate quotes from multiple carriers in one call',
                                ].map((item, i) => (
                                    <li key={i} className="flex items-start gap-2">
                                        <CheckCircle2 className="w-5 h-5 text-blue-600 mt-0.5 flex-shrink-0" />
                                        <span className="text-sm">{item}</span>
                                    </li>
                                ))}
                            </ul>
                            <div className="mt-8 pt-6 border-t">
                                <Link to="/register?role=merchant">
                                    <Button className="w-full rounded-sm h-11" data-testid="cta-business-register">
                                        Start Shipping <ArrowRight className="w-4 h-4 ml-2" />
                                    </Button>
                                </Link>
                                <p className="text-xs text-muted-foreground text-center mt-3">Free to start · No contracts · Pay per shipment</p>
                            </div>
                        </div>
                        
                        <div className="bg-card rounded-sm p-8 border shadow-sm">
                            <div className="w-12 h-12 rounded-sm bg-emerald-100 flex items-center justify-center mb-6">
                                <Truck className="w-6 h-6 text-emerald-600" />
                            </div>
                            <h3 className="font-heading font-bold text-xl mb-2">For Drivers & Logistics Providers</h3>
                            <p className="text-muted-foreground mb-6">"I want to earn with my vehicle or warehouse"</p>
                            <ul className="space-y-3">
                                {[
                                    'Go online, get matched to nearby jobs instantly',
                                    'Accept/reject jobs from your phone',
                                    'Build your reputation with the Trust Tier system',
                                    'Manage your fleet with staff assignments',
                                    'Get your own public business page',
                                    'Wallet with dedicated virtual account',
                                ].map((item, i) => (
                                    <li key={i} className="flex items-start gap-2">
                                        <CheckCircle2 className="w-5 h-5 text-emerald-600 mt-0.5 flex-shrink-0" />
                                        <span className="text-sm">{item}</span>
                                    </li>
                                ))}
                            </ul>
                            <div className="mt-8 pt-6 border-t">
                                <Link to="/register?role=provider">
                                    <Button variant="outline" className="w-full rounded-sm h-11 border-emerald-600/30 text-emerald-700 hover:bg-emerald-50 dark:text-emerald-400 dark:hover:bg-emerald-950/30" data-testid="cta-driver-register">
                                        Start Earning <ArrowRight className="w-4 h-4 ml-2" />
                                    </Button>
                                </Link>
                                <p className="text-xs text-muted-foreground text-center mt-3">Verified in 24 hours · Instant wallet setup</p>
                            </div>
                        </div>
                    </div>
                </div>
            </section>

            {/* How it Works */}
            <section id="how-it-works" className="py-24 px-6 bg-primary text-primary-foreground">
                <div className="max-w-7xl mx-auto">
                    <div className="text-center mb-16">
                        <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">From Integration to Delivery in 4 Steps</h2>
                        <p className="opacity-80 max-w-2xl mx-auto">
                            Whether you use the dashboard or the API, the flow is the same.
                        </p>
                    </div>
                    
                    <div className="grid md:grid-cols-4 gap-8">
                        {[
                            { step: '01', title: 'Connect', desc: 'Create an account and generate API keys, or use the dashboard directly. Connect your platform for automated order flow.' },
                            { step: '02', title: 'Ship or Store', desc: 'Create a shipment or book storage. Our matching engine finds the optimal carrier from your connected network.' },
                            { step: '03', title: 'Track', desc: 'Real-time GPS tracking, status webhooks, and QR-verified handoffs. Your customers see live updates.' },
                            { step: '04', title: 'Scale', desc: 'Analytics, trust tiers, and multi-carrier routing help you grow. The platform handles the complexity.' },
                        ].map((item, i) => (
                            <div key={i} className="relative">
                                <div className="text-6xl font-heading font-black opacity-10 absolute -top-4 -left-2">{item.step}</div>
                                <div className="relative pt-8">
                                    <h3 className="font-heading font-bold text-lg mb-3">{item.title}</h3>
                                    <p className="opacity-70 text-sm">{item.desc}</p>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            </section>

            {/* Asset Types */}
            <section className="py-24 px-6 bg-secondary/30">
                <div className="max-w-7xl mx-auto">
                    <div className="text-center mb-16">
                        <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">Full Logistics Network</h2>
                        <p className="text-muted-foreground max-w-2xl mx-auto">
                            From cold storage to last-mile delivery bikes. Every logistics asset type, one infrastructure layer.
                        </p>
                    </div>
                    
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
                        {[
                            { icon: Warehouse, label: 'Warehouses', desc: 'Dry, cold, & dark stores' },
                            { icon: Truck, label: 'Trucks & Vans', desc: 'All wheeler types' },
                            { icon: Bike, label: 'Bikes & Riders', desc: 'Last-mile delivery' },
                            { icon: Package, label: 'Fulfilment', desc: 'Pick, pack & ship' },
                        ].map((item, i) => (
                            <div key={i} className="bg-card border rounded-sm p-6 text-center card-interactive">
                                <item.icon className="w-8 h-8 mx-auto mb-4 text-muted-foreground" />
                                <div className="font-heading font-bold text-base mb-1">{item.label}</div>
                                <div className="text-xs text-muted-foreground">{item.desc}</div>
                            </div>
                        ))}
                    </div>
                </div>
            </section>

            {/* Use Cases */}
            <section id="use-cases" className="py-24 px-6">
                <div className="max-w-7xl mx-auto">
                    <div className="text-center mb-16">
                        <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">Built for Every Industry</h2>
                        <p className="text-muted-foreground max-w-2xl mx-auto">
                            Any business that moves or stores goods can plug into strapQ's infrastructure.
                        </p>
                    </div>
                    
                    <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
                        {[
                            {
                                title: 'E-Commerce & Marketplaces',
                                desc: 'Live delivery rates at checkout. Automatic shipment creation on order confirmation. Tracking pushed to customers via webhooks.',
                                icon: Globe,
                                color: 'text-blue-600',
                                bg: 'bg-blue-100',
                            },
                            {
                                title: 'Agriculture & Cold Chain',
                                desc: 'Temperature-monitored storage for perishables. IoT alerts when thresholds are breached. Cold chain logistics from farm to market.',
                                icon: Thermometer,
                                color: 'text-emerald-600',
                                bg: 'bg-emerald-100',
                            },
                            {
                                title: 'Manufacturing & B2B',
                                desc: 'Multi-stop route scheduling. Fleet management with staff roles. Bulk shipments across states with carrier comparison.',
                                icon: Building2,
                                color: 'text-purple-600',
                                bg: 'bg-purple-100',
                            },
                            {
                                title: 'FMCG Distribution',
                                desc: 'Recurring delivery schedules. Route-based slot booking. Multi-carrier network for national coverage.',
                                icon: Package,
                                color: 'text-amber-600',
                                bg: 'bg-amber-100',
                            },
                            {
                                title: 'Third-Party Logistics (3PL)',
                                desc: 'White-label your logistics operation. Manage drivers, vehicles, and warehouses. Public business page for client acquisition.',
                                icon: Truck,
                                color: 'text-red-600',
                                bg: 'bg-red-100',
                            },
                            {
                                title: 'Developers & Platforms',
                                desc: 'REST API with scoped keys and webhooks. Build logistics into any application. No fleet, no warehouses — just code.',
                                icon: Code2,
                                color: 'text-cyan-600',
                                bg: 'bg-cyan-100',
                            },
                        ].map((item, i) => (
                            <div key={i} className="bg-card border rounded-sm p-6 card-interactive">
                                <div className={`w-11 h-11 rounded-sm ${item.bg} flex items-center justify-center mb-4`}>
                                    <item.icon className={`w-5 h-5 ${item.color}`} />
                                </div>
                                <h3 className="font-heading font-bold text-base mb-2">{item.title}</h3>
                                <p className="text-sm text-muted-foreground leading-relaxed">{item.desc}</p>
                            </div>
                        ))}
                    </div>
                </div>
            </section>

            {/* CTA Section */}
            <section className="py-24 px-6 bg-secondary/30">
                <div className="max-w-4xl mx-auto text-center">
                    <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-6">Ready to Build on strapQ?</h2>
                    <p className="text-muted-foreground mb-8 max-w-2xl mx-auto">
                        Create your account and start integrating in minutes. Use the dashboard for manual operations
                        or the API for full automation. No contracts, no minimums.
                    </p>
                    <div className="flex flex-col sm:flex-row gap-4 justify-center">
                        <Link to="/register">
                            <Button size="lg" className="rounded-sm h-12 px-8" data-testid="cta-register-btn">
                                Create Free Account <ChevronRight className="w-5 h-5 ml-1" />
                            </Button>
                        </Link>
                        <Link to="/developers">
                            <Button variant="outline" size="lg" className="rounded-sm h-12 px-8">
                                <Terminal className="w-4 h-4 mr-2" />
                                Developer Docs
                            </Button>
                        </Link>
                    </div>
                </div>
            </section>

            {/* Footer */}
            <footer className="py-12 px-6 border-t">
                <div className="max-w-7xl mx-auto">
                    <div className="grid md:grid-cols-4 gap-8 mb-8">
                        <div>
                            <div className="flex items-center gap-2 mb-4">
                                <img src="/strapq-logo.png" alt="strapQ" className="w-7 h-7 object-contain" />
                                <span className="font-heading font-bold text-lg">strapQ</span>
                            </div>
                            <p className="text-sm text-muted-foreground leading-relaxed">
                                The digital infrastructure platform for logistics in Africa. Ship, store, and track at any scale.
                            </p>
                        </div>
                        <div>
                            <h4 className="font-heading font-semibold text-sm mb-3">Platform</h4>
                            <ul className="space-y-2 text-sm text-muted-foreground">
                                <li><a href="#infrastructure" className="hover:text-foreground transition-colors">Infrastructure</a></li>
                                <li><a href="#use-cases" className="hover:text-foreground transition-colors">Use Cases</a></li>
                                <li><a href="#how-it-works" className="hover:text-foreground transition-colors">How it Works</a></li>
                            </ul>
                        </div>
                        <div>
                            <h4 className="font-heading font-semibold text-sm mb-3">Developers</h4>
                            <ul className="space-y-2 text-sm text-muted-foreground">
                                <li><Link to="/developers" className="hover:text-foreground transition-colors">API Documentation</Link></li>
                                <li><Link to="/register" className="hover:text-foreground transition-colors">Get API Keys</Link></li>
                            </ul>
                        </div>
                        <div>
                            <h4 className="font-heading font-semibold text-sm mb-3">Get Started</h4>
                            <ul className="space-y-2 text-sm text-muted-foreground">
                                <li><Link to="/register" className="hover:text-foreground transition-colors">Create Account</Link></li>
                                <li><Link to="/login" className="hover:text-foreground transition-colors">Sign In</Link></li>
                            </ul>
                        </div>
                    </div>
                    <div className="pt-8 border-t flex flex-col md:flex-row justify-between items-center gap-4">
                        <div className="text-sm text-muted-foreground">
                            &copy; {new Date().getFullYear()} strapQ. All rights reserved. Made in Nigeria.
                        </div>
                        <div className="flex items-center gap-6">
                            <Globe className="w-4 h-4 text-muted-foreground" />
                            <span className="text-sm text-muted-foreground">Lagos &bull; Abuja &bull; Port Harcourt &bull; Kaduna</span>
                        </div>
                    </div>
                </div>
            </footer>
        </div>
    );
}
