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
    Zap, 
    Globe,
    ChevronRight,
    CheckCircle2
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
                        <div className="w-8 h-8 bg-primary rounded-sm flex items-center justify-center">
                            <Package className="w-5 h-5 text-primary-foreground" />
                        </div>
                        <span className="font-heading font-bold text-xl tracking-tight">strapQ</span>
                    </Link>
                    
                    <div className="hidden md:flex items-center gap-8">
                        <a href="#features" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Features</a>
                        <a href="#how-it-works" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">How it Works</a>
                        <a href="#pricing" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Pricing</a>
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
                                <Zap className="w-4 h-4 text-amber-500" />
                                Logistics made intelligent
                            </motion.div>
                            
                            <motion.h1 
                                variants={fadeInUp}
                                className="font-heading font-black text-4xl sm:text-5xl lg:text-6xl leading-tight mb-6"
                            >
                                Your Assets.
                                <br />
                                <span className="text-muted-foreground">Your Network.</span>
                                <br />
                                One Platform.
                            </motion.h1>
                            
                            <motion.p 
                                variants={fadeInUp}
                                className="text-lg text-muted-foreground mb-8 max-w-lg"
                            >
                                Digitize warehouses, trucks, bikes & more. Connect with MSMEs. 
                                Optimize logistics with intelligent matching. Earn more, spend less.
                            </motion.p>
                            
                            <motion.div variants={fadeInUp} className="flex flex-col sm:flex-row gap-4">
                                <Link to="/register">
                                    <Button size="lg" className="w-full sm:w-auto rounded-sm h-12 px-6" data-testid="hero-cta-btn">
                                        Start Moving <ArrowRight className="w-5 h-5 ml-2" />
                                    </Button>
                                </Link>
                                <Link to="/register">
                                    <Button variant="outline" size="lg" className="w-full sm:w-auto rounded-sm h-12 px-6" data-testid="hero-earn-btn">
                                        Start Earning
                                    </Button>
                                </Link>
                            </motion.div>
                            
                            <motion.div variants={fadeInUp} className="flex items-center gap-6 mt-10 pt-10 border-t">
                                <div>
                                    <div className="font-heading font-bold text-2xl">500+</div>
                                    <div className="text-sm text-muted-foreground">Active Assets</div>
                                </div>
                                <div className="w-px h-10 bg-border"></div>
                                <div>
                                    <div className="font-heading font-bold text-2xl">₦50M+</div>
                                    <div className="text-sm text-muted-foreground">Monthly Volume</div>
                                </div>
                                <div className="w-px h-10 bg-border"></div>
                                <div>
                                    <div className="font-heading font-bold text-2xl">15+</div>
                                    <div className="text-sm text-muted-foreground">Cities</div>
                                </div>
                            </motion.div>
                        </div>
                        
                        <motion.div 
                            variants={fadeInUp}
                            className="relative"
                        >
                            <div className="aspect-square relative">
                                <img 
                                    src="https://images.unsplash.com/photo-1601912552080-0fb89fd08042?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1MDZ8MHwxfHNlYXJjaHwyfHxtb2Rlcm4lMjBsb2dpc3RpY3MlMjB3YXJlaG91c2UlMjBkcm9uZSUyMGRlbGl2ZXJ5JTIwdHJ1Y2t8ZW58MHx8fHwxNzc0MDIwNzA5fDA&ixlib=rb-4.1.0&q=85"
                                    alt="Logistics warehouse"
                                    className="w-full h-full object-cover rounded-sm shadow-2xl"
                                />
                                
                                {/* Floating cards */}
                                <div className="absolute -left-6 top-1/4 glass rounded-sm p-4 shadow-xl animate-slide-up">
                                    <div className="flex items-center gap-3">
                                        <div className="w-10 h-10 rounded-sm bg-emerald-100 flex items-center justify-center">
                                            <Truck className="w-5 h-5 text-emerald-600" />
                                        </div>
                                        <div>
                                            <div className="text-xs text-muted-foreground">Available</div>
                                            <div className="font-semibold">12 Trucks Nearby</div>
                                        </div>
                                    </div>
                                </div>
                                
                                <div className="absolute -right-6 bottom-1/4 glass rounded-sm p-4 shadow-xl animate-slide-up" style={{ animationDelay: '0.2s' }}>
                                    <div className="flex items-center gap-3">
                                        <div className="w-10 h-10 rounded-sm bg-blue-100 flex items-center justify-center">
                                            <Warehouse className="w-5 h-5 text-blue-600" />
                                        </div>
                                        <div>
                                            <div className="text-xs text-muted-foreground">Storage</div>
                                            <div className="font-semibold">5 Cold Stores</div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </motion.div>
                    </motion.div>
                </div>
            </section>

            {/* Features Section */}
            <section id="features" className="py-24 px-6 bg-secondary/30">
                <div className="max-w-7xl mx-auto">
                    <div className="text-center mb-16">
                        <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">Two Modes. One Platform.</h2>
                        <p className="text-muted-foreground max-w-2xl mx-auto">
                            Switch between Merchant and Provider modes instantly. No separate accounts needed.
                        </p>
                    </div>
                    
                    <div className="grid md:grid-cols-2 gap-8">
                        {/* Merchant Mode */}
                        <div className="bg-card rounded-sm p-8 border shadow-sm">
                            <div className="w-12 h-12 rounded-sm bg-blue-100 flex items-center justify-center mb-6">
                                <Package className="w-6 h-6 text-blue-600" />
                            </div>
                            <h3 className="font-heading font-bold text-xl mb-2">Merchant Mode</h3>
                            <p className="text-muted-foreground mb-6">"I want to Move/Store"</p>
                            <ul className="space-y-3">
                                {['Find trucks, bikes & drones instantly', 'Book warehouses & cold storage', 'Track shipments in real-time', 'Integrate with your e-commerce store'].map((item, i) => (
                                    <li key={i} className="flex items-start gap-2">
                                        <CheckCircle2 className="w-5 h-5 text-blue-600 mt-0.5 flex-shrink-0" />
                                        <span>{item}</span>
                                    </li>
                                ))}
                            </ul>
                        </div>
                        
                        {/* Provider Mode */}
                        <div className="bg-card rounded-sm p-8 border shadow-sm">
                            <div className="w-12 h-12 rounded-sm bg-emerald-100 flex items-center justify-center mb-6">
                                <Truck className="w-6 h-6 text-emerald-600" />
                            </div>
                            <h3 className="font-heading font-bold text-xl mb-2">Provider Mode</h3>
                            <p className="text-muted-foreground mb-6">"I want to Earn"</p>
                            <ul className="space-y-3">
                                {['List your trucks, warehouses & assets', 'Accept jobs & manage capacity', 'Track earnings & payouts', 'Become a Trusted Partner for priority access'].map((item, i) => (
                                    <li key={i} className="flex items-start gap-2">
                                        <CheckCircle2 className="w-5 h-5 text-emerald-600 mt-0.5 flex-shrink-0" />
                                        <span>{item}</span>
                                    </li>
                                ))}
                            </ul>
                        </div>
                    </div>
                </div>
            </section>

            {/* Asset Types */}
            <section className="py-24 px-6">
                <div className="max-w-7xl mx-auto">
                    <div className="text-center mb-16">
                        <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">The Infrastructure Grid</h2>
                        <p className="text-muted-foreground max-w-2xl mx-auto">
                            From cold storage to last-mile delivery bikes. All asset types supported.
                        </p>
                    </div>
                    
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
                        {[
                            { icon: Warehouse, label: 'Warehouses', count: '150+' },
                            { icon: Truck, label: 'Trucks', count: '200+' },
                            { icon: Bike, label: 'Bikes', count: '100+' },
                            { icon: Package, label: 'Dark Stores', count: '50+' },
                        ].map((item, i) => (
                            <div key={i} className="bg-card border rounded-sm p-6 text-center card-interactive">
                                <item.icon className="w-8 h-8 mx-auto mb-4 text-muted-foreground" />
                                <div className="font-heading font-bold text-2xl mb-1">{item.count}</div>
                                <div className="text-sm text-muted-foreground">{item.label}</div>
                            </div>
                        ))}
                    </div>
                </div>
            </section>

            {/* How it Works */}
            <section id="how-it-works" className="py-24 px-6 bg-primary text-primary-foreground">
                <div className="max-w-7xl mx-auto">
                    <div className="text-center mb-16">
                        <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">Intelligent Matching</h2>
                        <p className="opacity-80 max-w-2xl mx-auto">
                            Our heuristic engine finds the optimal combination of assets for your needs.
                        </p>
                    </div>
                    
                    <div className="grid md:grid-cols-3 gap-8">
                        {[
                            { step: '01', title: 'Describe Your Need', desc: 'Tell us what you need to move or store. Our system understands quantities, dimensions, and requirements.' },
                            { step: '02', title: 'Get Bundled Options', desc: 'Receive optimized combinations of transport + storage. Save up to 15% with bundled logistics.' },
                            { step: '03', title: 'Book & Track', desc: 'One-click booking. Real-time tracking. QR-based handoff confirmations.' },
                        ].map((item, i) => (
                            <div key={i} className="relative">
                                <div className="text-6xl font-heading font-black opacity-10 absolute -top-4 -left-2">{item.step}</div>
                                <div className="relative pt-8">
                                    <h3 className="font-heading font-bold text-xl mb-3">{item.title}</h3>
                                    <p className="opacity-70">{item.desc}</p>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            </section>

            {/* Pricing Section */}
            <section id="pricing" className="py-24 px-6">
                <div className="max-w-7xl mx-auto">
                    <div className="text-center mb-16">
                        <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">Simple, Transparent Pricing</h2>
                        <p className="text-muted-foreground max-w-2xl mx-auto">
                            Pay only for what you use. No hidden fees.
                        </p>
                    </div>
                    
                    <div className="grid md:grid-cols-3 gap-8">
                        {/* Transaction Fees */}
                        <div className="bg-card border rounded-sm p-8">
                            <h3 className="font-heading font-bold text-lg mb-4">Transaction Fees</h3>
                            <div className="space-y-4">
                                <div className="flex justify-between items-center pb-4 border-b">
                                    <span>Delivery Commission</span>
                                    <span className="font-bold">2%</span>
                                </div>
                                <div className="flex justify-between items-center">
                                    <span>Storage Commission</span>
                                    <span className="font-bold">5%</span>
                                </div>
                            </div>
                        </div>
                        
                        {/* Fleet Management */}
                        <div className="bg-card border rounded-sm p-8 border-primary relative">
                            <div className="absolute -top-3 left-6 px-3 py-1 bg-primary text-primary-foreground text-xs font-medium rounded-sm">
                                Popular
                            </div>
                            <h3 className="font-heading font-bold text-lg mb-4">Fleet Management SaaS</h3>
                            <div className="space-y-4">
                                <div className="flex justify-between items-center pb-4 border-b">
                                    <span>Light Vehicle</span>
                                    <span className="font-bold">$2/mo</span>
                                </div>
                                <div className="flex justify-between items-center pb-4 border-b">
                                    <span>Medium Vehicle</span>
                                    <span className="font-bold">$3/mo</span>
                                </div>
                                <div className="flex justify-between items-center">
                                    <span>Heavy Vehicle</span>
                                    <span className="font-bold">$5/mo</span>
                                </div>
                            </div>
                        </div>
                        
                        {/* Trusted Partner */}
                        <div className="bg-card border rounded-sm p-8">
                            <div className="badge-gold inline-flex items-center gap-1.5 px-2 py-1 text-xs font-medium rounded mb-4">
                                <Shield className="w-3 h-3" /> Trusted Partner
                            </div>
                            <h3 className="font-heading font-bold text-lg mb-4">Premium Listing</h3>
                            <p className="text-muted-foreground mb-4">Background checks, insurance verification, priority placement.</p>
                            <div className="font-bold text-2xl">₦5,000<span className="text-sm font-normal text-muted-foreground">/mo</span></div>
                        </div>
                    </div>
                </div>
            </section>

            {/* CTA Section */}
            <section className="py-24 px-6 bg-secondary/30">
                <div className="max-w-4xl mx-auto text-center">
                    <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-6">Ready to Transform Your Logistics?</h2>
                    <p className="text-muted-foreground mb-8 max-w-2xl mx-auto">
                        Join hundreds of Nigerian businesses already using strapQ to move goods smarter.
                    </p>
                    <Link to="/register">
                        <Button size="lg" className="rounded-sm h-12 px-8" data-testid="cta-register-btn">
                            Create Free Account <ChevronRight className="w-5 h-5 ml-1" />
                        </Button>
                    </Link>
                </div>
            </section>

            {/* Footer */}
            <footer className="py-12 px-6 border-t">
                <div className="max-w-7xl mx-auto flex flex-col md:flex-row justify-between items-center gap-6">
                    <div className="flex items-center gap-2">
                        <div className="w-8 h-8 bg-primary rounded-sm flex items-center justify-center">
                            <Package className="w-5 h-5 text-primary-foreground" />
                        </div>
                        <span className="font-heading font-bold text-xl">strapQ</span>
                    </div>
                    <div className="text-sm text-muted-foreground">
                        © 2024 strapQ. All rights reserved. Made in Nigeria.
                    </div>
                    <div className="flex items-center gap-6">
                        <Globe className="w-5 h-5 text-muted-foreground" />
                        <span className="text-sm text-muted-foreground">Lagos • Kaduna • Port Harcourt</span>
                    </div>
                </div>
            </footer>
        </div>
    );
}
