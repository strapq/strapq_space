import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Button } from '@/components/ui/button';
import { useFeatures } from '@/hooks/usePublicConfig';
import {
    Truck, Warehouse, Bike, ArrowRight, Shield, Globe, ChevronRight, CheckCircle2, MapPin, Sparkles,
    User, Store, Search, Handshake, ThumbsUp, PackageCheck, Banknote, KeyRound, Network,
} from 'lucide-react';

const SUPPORT_EMAIL = process.env.REACT_APP_SUPPORT_EMAIL || '';
const SUPPORT_WHATSAPP = process.env.REACT_APP_SUPPORT_WHATSAPP || '';   // e.g. 2348031234567

const fadeInUp = { initial: { opacity: 0, y: 20 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.5 } };
const stagger = { animate: { transition: { staggerChildren: 0.1 } } };

const AUDIENCES = [
    { icon: User, title: 'Individuals', desc: 'Send a package across town or across states.', role: 'basic', cta: 'Send a package', tone: 'bg-slate-100 text-slate-700' },
    { icon: Store, title: 'Businesses', desc: 'Deliver to your customers and partners, now or on a schedule.', role: 'merchant', cta: 'Start shipping', tone: 'bg-blue-100 text-blue-700' },
    { icon: Truck, title: 'Drivers', desc: 'Earn with your bike, keke, car, van, bus or truck.', role: 'driver', cta: 'Start earning', tone: 'bg-emerald-100 text-emerald-700' },
    { icon: Warehouse, title: 'Storage owners', desc: 'Rent out your warehouse or cold room to verified businesses.', role: 'provider', cta: 'List your space', tone: 'bg-amber-100 text-amber-700' },
];

const STEPS = [
    { icon: Search, title: 'Find drivers instantly or schedule', desc: 'Nearby verified drivers see it right away — or pick a date and let drivers come to you.' },
    { icon: Handshake, title: 'Negotiate', desc: 'Set your price; drivers accept it or send a counter-offer.' },
    { icon: ThumbsUp, title: 'Driver accepts', desc: 'Agree on a price and the job is confirmed.' },
    { icon: MapPin, title: 'Track', desc: 'Follow the driver live on the map and chat in the app.' },
    { icon: PackageCheck, title: 'Delivery made', desc: 'Your recipient checks the goods and gives the driver their delivery code.' },
    { icon: Banknote, title: 'Payment confirmed', desc: 'You pay the driver the agreed price — cash or bank transfer.' },
];

const FAQ = [
    { q: 'Do I need an email to sign up?', a: 'No. Individuals and unregistered businesses can sign up with just a WhatsApp number and log in with it.' },
    { q: 'How do I pay the driver?', a: 'Directly, in cash or by bank transfer, at the price you agreed in the app.' },
    { q: 'What if the person receiving it isn\'t on strapQ?', a: 'Add their phone number or email. They get a secure link to track the delivery and see the code to give the driver.' },
    { q: 'Where do you operate?', a: 'Anywhere in Nigeria where verified drivers are online.' },
];

function Section({ id, className = '', title, subtitle, children }) {
    return (
        <section id={id} className={`py-20 px-6 ${className}`}>
            <div className="max-w-6xl mx-auto">
                <div className="text-center mb-12">
                    <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-3">{title}</h2>
                    {subtitle && <p className="text-muted-foreground max-w-2xl mx-auto">{subtitle}</p>}
                </div>
                {children}
            </div>
        </section>
    );
}

export default function LandingPage() {
    const features = useFeatures();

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
                        <a href="#how-it-works" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">How it works</a>
                        <a href="#who" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Who it's for</a>
                        <a href="#providers" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Logistics providers</a>
                        <a href="#faq" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">FAQ</a>
                    </div>
                    <div className="flex items-center gap-3">
                        <Link to="/login"><Button variant="ghost" size="sm" data-testid="nav-login-btn">Sign In</Button></Link>
                        <Link to="/register"><Button size="sm" className="rounded-sm" data-testid="nav-register-btn">Get Started <ArrowRight className="w-4 h-4 ml-1" /></Button></Link>
                    </div>
                </div>
            </nav>

            {/* Hero */}
            <section className="landing-hero pt-32 pb-20 px-6">
                <div className="max-w-7xl mx-auto">
                    <motion.div className="grid lg:grid-cols-2 gap-16 items-center" initial="initial" animate="animate" variants={stagger}>
                        <div>
                            <motion.div variants={fadeInUp} className="inline-flex items-center gap-2 px-3 py-1.5 bg-secondary rounded-full text-sm font-medium mb-6">
                                <Sparkles className="w-4 h-4 text-amber-500" />
                                Verified drivers · Live tracking · Safe delivery
                            </motion.div>
                            <motion.h1 variants={fadeInUp} className="font-heading font-black text-4xl sm:text-5xl lg:text-6xl leading-tight mb-6">
                                Send and store goods anywhere in Nigeria
                            </motion.h1>
                            <motion.p variants={fadeInUp} className="text-lg text-muted-foreground mb-8 max-w-lg">
                                Find a verified driver nearby in minutes or schedule for later, agree a price, track every step,
                                and confirm delivery with a one-time code.
                            </motion.p>
                            <motion.div variants={fadeInUp} className="flex flex-col sm:flex-row gap-3">
                                <Link to="/register"><Button size="lg" className="w-full sm:w-auto rounded-sm h-12 px-6" data-testid="hero-cta-btn">Send a delivery <ArrowRight className="w-5 h-5 ml-2" /></Button></Link>
                                <Link to="/register?role=driver"><Button variant="outline" size="lg" className="w-full sm:w-auto rounded-sm h-12 px-6" data-testid="hero-driver-btn"><Bike className="w-4 h-4 mr-2" />Drive with strapQ</Button></Link>
                            </motion.div>
                            <motion.div variants={fadeInUp} className="flex flex-wrap items-center gap-x-6 gap-y-3 mt-10 pt-8 border-t text-sm text-muted-foreground">
                                <span className="flex items-center gap-2"><Shield className="w-5 h-5 text-emerald-600" />Verified drivers</span>
                                <span className="flex items-center gap-2"><MapPin className="w-5 h-5 text-red-600" />Live tracking</span>
                                <span className="flex items-center gap-2"><KeyRound className="w-5 h-5 text-blue-600" />Code-confirmed delivery</span>
                            </motion.div>
                        </div>
                        <motion.div variants={fadeInUp}>
                            <img
                                src="https://images.unsplash.com/photo-1601912552080-0fb89fd08042?crop=entropy&cs=srgb&fm=jpg&q=85"
                                alt="Goods being loaded for delivery"
                                className="w-full aspect-square object-cover rounded-sm shadow-2xl"
                            />
                        </motion.div>
                    </motion.div>
                </div>
            </section>

            {/* How it works */}
            <section id="how-it-works" className="py-20 px-6 bg-primary text-primary-foreground">
                <div className="max-w-6xl mx-auto">
                    <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-12 text-center">How it works</h2>
                    <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-x-8 gap-y-10">
                        {STEPS.map((s, i) => (
                            <div key={s.title} className="flex gap-4">
                                <div className="w-10 h-10 rounded-full bg-primary-foreground/15 flex items-center justify-center shrink-0 font-heading font-bold">{i + 1}</div>
                                <div>
                                    <h3 className="font-heading font-bold text-lg mb-1 flex items-center gap-2"><s.icon className="w-4 h-4 opacity-80" />{s.title}</h3>
                                    <p className="opacity-75 text-sm leading-relaxed">{s.desc}</p>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            </section>

            {/* Who it's for */}
            <Section id="who" title="Who it's for">
                <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6">
                    {AUDIENCES.map((a) => (
                        <div key={a.title} className="bg-card border rounded-sm p-6 flex flex-col card-interactive">
                            <div className={`w-11 h-11 rounded-sm flex items-center justify-center mb-4 ${a.tone}`}><a.icon className="w-5 h-5" /></div>
                            <h3 className="font-heading font-bold text-lg mb-2">{a.title}</h3>
                            <p className="text-sm text-muted-foreground mb-6 flex-1">{a.desc}</p>
                            <Link to={`/register?role=${a.role}`}><Button variant="outline" className="w-full rounded-sm" data-testid={`cta-${a.role}`}>{a.cta} <ArrowRight className="w-4 h-4 ml-1" /></Button></Link>
                        </div>
                    ))}
                </div>
            </Section>

            {/* Logistics providers */}
            <section id="providers" className="py-20 px-6 bg-secondary/30">
                <div className="max-w-5xl mx-auto bg-card border rounded-sm p-8 sm:p-12 grid md:grid-cols-[1fr_auto] gap-8 items-center">
                    <div>
                        <div className="w-12 h-12 rounded-sm bg-primary/10 flex items-center justify-center mb-4"><Network className="w-6 h-6 text-primary" /></div>
                        <h2 className="font-heading font-bold text-2xl sm:text-3xl mb-3">Are you a logistics provider?</h2>
                        <p className="text-muted-foreground mb-4 max-w-xl">
                            Sign up to connect to the strapQ logistics network and help businesses move and store their goods.
                        </p>
                        <ul className="space-y-2 text-sm">
                            {['Get delivery and storage requests from businesses', 'Bring your drivers, vehicles and warehouses', 'A public business page businesses can find and share'].map((p) => (
                                <li key={p} className="flex items-start gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-600 mt-0.5 shrink-0" />{p}</li>
                            ))}
                        </ul>
                    </div>
                    <div className="space-y-2 text-center">
                        <Link to="/register?role=provider"><Button size="lg" className="rounded-sm h-12 px-8" data-testid="cta-provider-network">Join the network <ArrowRight className="w-4 h-4 ml-2" /></Button></Link>
                        {!features.providers && <p className="text-xs text-muted-foreground max-w-[14rem]">Fleet sign-up is opening soon — storage owners can join today.</p>}
                    </div>
                </div>
            </section>

            {/* FAQ */}
            <Section id="faq" title="Questions">
                <div className="max-w-3xl mx-auto space-y-3">
                    {FAQ.map((f) => (
                        <details key={f.q} className="group bg-card border rounded-sm px-5 py-4">
                            <summary className="cursor-pointer list-none flex items-center justify-between gap-3 font-medium">
                                {f.q}
                                <ChevronRight className="w-4 h-4 shrink-0 transition-transform group-open:rotate-90" />
                            </summary>
                            <p className="text-sm text-muted-foreground mt-3 leading-relaxed">{f.a}</p>
                        </details>
                    ))}
                </div>
            </Section>

            {/* CTA */}
            <section className="py-20 px-6 bg-secondary/30">
                <div className="max-w-3xl mx-auto text-center">
                    <h2 className="font-heading font-bold text-3xl sm:text-4xl mb-4">Ready to move something?</h2>
                    <p className="text-muted-foreground mb-8">Create a free account in a minute — with your email or just your WhatsApp number.</p>
                    <Link to="/register"><Button size="lg" className="rounded-sm h-12 px-8" data-testid="cta-register-btn">Create free account <ChevronRight className="w-5 h-5 ml-1" /></Button></Link>
                </div>
            </section>

            {/* Footer */}
            <footer className="py-12 px-6 border-t">
                <div className="max-w-6xl mx-auto">
                    <div className="grid md:grid-cols-3 gap-8 mb-8">
                        <div>
                            <div className="flex items-center gap-2 mb-4">
                                <img src="/strapq-logo.png" alt="strapQ" className="w-7 h-7 object-contain" />
                                <span className="font-heading font-bold text-lg">strapQ</span>
                            </div>
                            <p className="text-sm text-muted-foreground leading-relaxed">Send, store and track goods anywhere in Nigeria.</p>
                        </div>
                        <div>
                            <h4 className="font-heading font-semibold text-sm mb-3">Get started</h4>
                            <ul className="space-y-2 text-sm text-muted-foreground">
                                <li><Link to="/register?role=basic" className="hover:text-foreground">Send a package</Link></li>
                                <li><Link to="/register?role=merchant" className="hover:text-foreground">Business account</Link></li>
                                <li><Link to="/register?role=driver" className="hover:text-foreground">Become a driver</Link></li>
                                <li><Link to="/register?role=provider" className="hover:text-foreground">Logistics & storage providers</Link></li>
                                <li><Link to="/developers" className="hover:text-foreground">Developers</Link></li>
                            </ul>
                        </div>
                        <div>
                            <h4 className="font-heading font-semibold text-sm mb-3">Help</h4>
                            <ul className="space-y-2 text-sm text-muted-foreground">
                                <li><Link to="/login" className="hover:text-foreground">Sign in</Link></li>
                                <li><Link to="/support" className="hover:text-foreground">Support</Link></li>
                                {SUPPORT_EMAIL && <li><a href={`mailto:${SUPPORT_EMAIL}`} className="hover:text-foreground">{SUPPORT_EMAIL}</a></li>}
                                {SUPPORT_WHATSAPP && <li><a href={`https://wa.me/${SUPPORT_WHATSAPP}`} target="_blank" rel="noreferrer" className="hover:text-foreground">WhatsApp us</a></li>}
                            </ul>
                        </div>
                    </div>
                    <div className="pt-8 border-t flex flex-col md:flex-row justify-between items-center gap-4 text-sm text-muted-foreground">
                        <div>&copy; {new Date().getFullYear()} strapQ. All rights reserved. Made in Nigeria.</div>
                        <div className="flex items-center gap-2"><Globe className="w-4 h-4" />Nigeria-wide</div>
                    </div>
                </div>
            </footer>
        </div>
    );
}
