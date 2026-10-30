import { useState, useEffect, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import {
    ArrowRight,
    Code2,
    Zap,
    Shield,
    Globe,
    Truck,
    Warehouse,
    MapPin,
    Webhook,
    Key,
    ChevronRight,
    ChevronDown,
    Copy,
    Check,
    Terminal,
    BookOpen,
    Package,
    BarChart3,
    Lock,
    Clock,
    ArrowLeft,
    Wallet,
    Users,
    LayoutList,
    Hash,
    AlertTriangle,
} from 'lucide-react';
import { CodeTabs, CodeLangProvider, CodeLangSwitcher, CODE_LANGS } from '@/components/developers/CodeTabs';
import {
    FIRST_CALL,
    CREATE_SHIPMENT,
    TRACK_SHIPMENT,
    SUBSCRIBE_WEBHOOKS,
    LIST_SHIPMENTS,
    DELIVERY_RATES,
    STORAGE_BOOKING,
    FLEET_VEHICLE,
    ACCOUNT_BALANCE,
    VERIFY_SIGNATURE,
    AUTH_AND_ERRORS,
    GUIDE_CHECKOUT,
    GUIDE_WEBHOOKS,
    GUIDE_TRACKING,
    GUIDE_STORAGE,
    GUIDE_FULL_FLOW,
} from '@/data/apiSnippets';

const fadeInUp = {
    initial: { opacity: 0, y: 20 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: 0.5 }
};

const staggerContainer = {
    animate: { transition: { staggerChildren: 0.08 } }
};

// Reusable code block with copy button
function CodeBlock({ code, language = 'bash', title }) {
    const [copied, setCopied] = useState(false);
    const handleCopy = () => {
        navigator.clipboard.writeText(code);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
    };
    return (
        <div className="rounded-lg overflow-hidden border border-white/10 bg-[#0d1117]">
            {title && (
                <div className="flex items-center justify-between px-4 py-2 bg-white/5 border-b border-white/10">
                    <span className="text-xs text-gray-400 font-mono">{title}</span>
                    <button
                        onClick={handleCopy}
                        className="flex items-center gap-1 text-xs text-gray-400 hover:text-white transition-colors"
                    >
                        {copied ? <Check className="w-3.5 h-3.5 text-green-400" /> : <Copy className="w-3.5 h-3.5" />}
                        {copied ? 'Copied' : 'Copy'}
                    </button>
                </div>
            )}
            <pre className="p-4 overflow-x-auto text-sm leading-relaxed">
                <code className="text-gray-300 font-mono">{code}</code>
            </pre>
        </div>
    );
}

// API endpoint card
function EndpointCard({ method, path, description, scopes }) {
    const methodColors = {
        GET: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
        POST: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
        PUT: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
        DELETE: 'bg-red-500/15 text-red-400 border-red-500/30',
    };

    return (
        <div className="flex items-start gap-3 p-4 rounded-lg border border-white/8 bg-white/[0.02] hover:bg-white/[0.04] transition-colors group">
            <Badge
                variant="outline"
                className={`font-mono text-[11px] font-semibold px-2 py-0.5 ${methodColors[method] || methodColors.GET} shrink-0 mt-0.5`}
            >
                {method}
            </Badge>
            <div className="flex-1 min-w-0">
                <code className="text-sm text-gray-200 font-mono">{path}</code>
                <p className="text-xs text-gray-500 mt-1">{description}</p>
            </div>
            {scopes && (
                <Badge variant="outline" className="text-[10px] text-gray-500 border-gray-700 shrink-0">
                    {scopes}
                </Badge>
            )}
        </div>
    );
}

// Collapsible section for quickstart steps
function QuickstartStep({ number, title, children, defaultOpen = false }) {
    const [open, setOpen] = useState(defaultOpen);
    return (
        <div className="border border-white/8 rounded-xl overflow-hidden">
            <button
                onClick={() => setOpen(!open)}
                className="w-full flex items-center gap-4 p-5 text-left hover:bg-white/[0.02] transition-colors"
            >
                <div className="w-8 h-8 rounded-lg bg-blue-600/20 text-blue-400 flex items-center justify-center text-sm font-bold shrink-0">
                    {number}
                </div>
                <span className="font-semibold text-white flex-1">{title}</span>
                <ChevronDown className={`w-4 h-4 text-gray-500 transition-transform ${open ? 'rotate-180' : ''}`} />
            </button>
            {open && (
                <div className="px-5 pb-5 border-t border-white/5 pt-4">
                    {children}
                </div>
            )}
        </div>
    );
}

// ── Docs navigation ──
// Each item jumps to a section and (optionally) opens a tab inside it.
// `key` doubles as the URL hash, so links like /developers#guide-checkout-js are shareable.
const DOC_NAV = [
    {
        group: 'Getting Started',
        icon: Zap,
        items: [
            { key: 'quickstart', label: 'Quickstart (4 steps)', section: 'quickstart' },
            { key: 'auth', label: 'Authentication & errors', section: 'api-reference', refTab: 'auth' },
        ],
    },
    {
        group: 'Integration Guides',
        icon: BookOpen,
        items: [
            { key: 'guide-checkout', label: 'Checkout integration', section: 'examples', exTab: 'checkout' },
            { key: 'guide-webhooks', label: 'Receive webhooks', section: 'examples', exTab: 'webhooks' },
            { key: 'guide-tracking', label: 'Live tracking', section: 'examples', exTab: 'tracking' },
            { key: 'guide-storage', label: 'Book storage', section: 'examples', exTab: 'storage' },
            { key: 'guide-full', label: 'End-to-end order flow', section: 'examples', exTab: 'full' },
        ],
    },
    {
        group: 'API Reference',
        icon: Code2,
        items: [
            { key: 'ref-shipments', label: 'Shipments', section: 'api-reference', refTab: 'shipments' },
            { key: 'ref-tracking', label: 'Tracking', section: 'api-reference', refTab: 'tracking' },
            { key: 'ref-rates', label: 'Rates', section: 'api-reference', refTab: 'rates' },
            { key: 'ref-storage', label: 'Storage', section: 'api-reference', refTab: 'storage' },
            { key: 'ref-fleet', label: 'Fleet', section: 'api-reference', refTab: 'fleet' },
            { key: 'ref-accounts', label: 'Accounts & Wallet', section: 'api-reference', refTab: 'accounts' },
            { key: 'ref-webhooks', label: 'Webhooks', section: 'api-reference', refTab: 'webhooks' },
        ],
    },
];

const ALL_NAV_ITEMS = DOC_NAV.flatMap(g => g.items);
const DOC_SECTIONS = ['quickstart', 'api-reference', 'examples'];

function isNavItemActive(item, activeSection, refTab, exTab) {
    if (item.section !== activeSection) return false;
    if (item.refTab) return item.refTab === refTab;
    if (item.exTab) return item.exTab === exTab;
    return true;
}

// ── Integration guides: one scenario per tab, every language inside the code sample ──
const GUIDES = [
    {
        id: 'checkout',
        label: 'Checkout',
        icon: Package,
        title: 'E-commerce checkout',
        description: 'Show live delivery quotes at checkout, then create the shipment the moment the customer pays. The idempotency key makes retries safe.',
        endpoints: ['POST /v1/rates/delivery', 'POST /v1/shipments'],
        snippets: GUIDE_CHECKOUT,
    },
    {
        id: 'webhooks',
        label: 'Webhooks',
        icon: Webhook,
        title: 'Receive and verify webhooks',
        description: 'Verify the X-StrapQ-Signature HMAC against the raw body, react to shipment events, and return 200 fast. Samples for Express, Flask, ASP.NET Core and Spring Boot.',
        endpoints: ['shipment.*', 'iot.alert', 'payment.received'],
        snippets: GUIDE_WEBHOOKS,
    },
    {
        id: 'tracking',
        label: 'Tracking',
        icon: MapPin,
        title: 'Live tracking',
        description: 'Surface status, driver and ETA to your customers — a React widget for the front end, or a polling worker for back-office systems.',
        endpoints: ['GET /v1/tracking/{code}'],
        snippets: GUIDE_TRACKING,
    },
    {
        id: 'storage',
        label: 'Storage',
        icon: Warehouse,
        title: 'Find and book storage',
        description: 'Browse warehouses and cold stores by city and capacity, book slots for a period, and list your active bookings.',
        endpoints: ['GET /v1/storage/facilities', 'POST /v1/storage/bookings', 'GET /v1/storage/bookings'],
        snippets: GUIDE_STORAGE,
    },
    {
        id: 'full',
        label: 'Full flow',
        icon: LayoutList,
        title: 'End-to-end order flow',
        description: 'Create a shipment, track it, check your wallet and recent transactions, and list your fleet — the whole API surface in one script.',
        endpoints: ['shipments', 'tracking', 'accounts', 'fleet'],
        snippets: GUIDE_FULL_FLOW,
    },
];

// Tabbed code sample(s) shown under each API reference domain
function IntegrationSnippet({ items }) {
    return (
        <div className="mt-10 pt-8 border-t border-white/5">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-4">
                <div className="flex items-center gap-2">
                    <Code2 className="w-4 h-4 text-blue-400" />
                    <h4 className="text-sm font-semibold text-gray-200">Integration snippet</h4>
                </div>
                <span className="text-xs text-gray-500">{CODE_LANGS.map(l => l.label).join(' · ')}</span>
            </div>
            <div className={`grid gap-6 ${items.length > 1 ? 'xl:grid-cols-2' : ''}`}>
                {items.map(it => (
                    <CodeTabs key={it.title} title={it.title} snippets={it.snippets} className="min-w-0" />
                ))}
            </div>
        </div>
    );
}

// Sticky left sidebar (desktop)
function DocsSidebar({ activeSection, refTab, exTab, onNavigate }) {
    const navRef = useRef(null);

    // Keep the active item visible inside the (independently scrolling) sidebar
    useEffect(() => {
        const nav = navRef.current;
        const el = nav?.querySelector('[aria-current="location"]');
        if (!nav || !el) return;
        const top = el.offsetTop;
        if (top < nav.scrollTop + 40 || top > nav.scrollTop + nav.clientHeight - 80) {
            nav.scrollTo({ top: Math.max(0, top - nav.clientHeight / 3), behavior: 'smooth' });
        }
    }, [activeSection, refTab, exTab]);

    return (
        <nav ref={navRef} aria-label="Documentation" className="sticky top-20 max-h-[calc(100vh-6rem)] overflow-y-auto py-8 pr-4 pl-6 docs-sidebar-scroll">
            {DOC_NAV.map(group => {
                const GroupIcon = group.icon;
                return (
                    <div key={group.group} className="mb-7">
                        <div className="flex items-center gap-2 mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-gray-500">
                            <GroupIcon className="w-3.5 h-3.5" />
                            {group.group}
                        </div>
                        <ul className="space-y-0.5 border-l border-white/5 ml-3">
                            {group.items.map(item => {
                                const active = isNavItemActive(item, activeSection, refTab, exTab);
                                return (
                                    <li key={item.key}>
                                        <a
                                            id={`docs-nav-${item.key}`}
                                            href={`#${item.key}`}
                                            onClick={(e) => { e.preventDefault(); onNavigate(item); }}
                                            aria-current={active ? 'location' : undefined}
                                            className={`relative flex items-center gap-2 -ml-px pl-4 pr-2 py-1.5 text-[13px] border-l transition-all duration-200 ${active
                                                ? 'border-blue-400 text-white bg-gradient-to-r from-blue-500/10 to-transparent font-medium'
                                                : 'border-transparent text-gray-400 hover:text-gray-200 hover:border-white/20 hover:translate-x-0.5'
                                                }`}
                                        >
                                            <span className="truncate">{item.label}</span>
                                        </a>
                                    </li>
                                );
                            })}
                        </ul>
                    </div>
                );
            })}

            <CodeLangSwitcher className="mx-3 mb-4" />

            <div className="mt-4 mx-3 p-4 rounded-xl border border-blue-500/20 bg-gradient-to-br from-blue-500/10 to-purple-500/5">
                <p className="text-[11px] uppercase tracking-wider text-gray-500 mb-1">Base URL</p>
                <code className="text-xs text-blue-300 font-mono break-all">https://api.strapq.com/v1</code>
                <Link to="/register" id="docs-sidebar-get-keys" className="mt-3 flex items-center justify-center gap-1.5 w-full text-xs font-medium py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white transition-colors">
                    <Key className="w-3.5 h-3.5" />
                    Get API Keys
                </Link>
            </div>
        </nav>
    );
}

// Horizontal chip bar (mobile / tablet)
function DocsMobileNav({ activeSection, refTab, exTab, onNavigate }) {
    return (
        <div className="lg:hidden sticky top-[65px] z-40 backdrop-blur-xl bg-[#0a0a0f]/90 border-b border-white/5">
            <div className="flex gap-2 overflow-x-auto px-4 py-3 docs-sidebar-scroll">
                {ALL_NAV_ITEMS.map(item => {
                    const active = isNavItemActive(item, activeSection, refTab, exTab);
                    return (
                        <button
                            key={item.key}
                            id={`docs-chip-${item.key}`}
                            onClick={() => onNavigate(item)}
                            className={`shrink-0 flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full border transition-colors ${active
                                ? 'bg-blue-600 border-blue-500 text-white'
                                : 'border-white/10 text-gray-400 hover:text-white'
                                }`}
                        >
                            {item.label}
                        </button>
                    );
                })}
            </div>
        </div>
    );
}

export default function DevelopersPage() {
    const [refTab, setRefTab] = useState('shipments');
    const [exTab, setExTab] = useState('checkout');
    const [activeSection, setActiveSection] = useState('quickstart');

    const navigateTo = useCallback((item, smooth = true) => {
        if (item.refTab) setRefTab(item.refTab);
        if (item.exTab) setExTab(item.exTab);
        window.history.replaceState(null, '', `#${item.key}`);
        // Wait a frame so the tab content renders before scrolling
        requestAnimationFrame(() => {
            document.getElementById(item.section)?.scrollIntoView({ behavior: smooth ? 'smooth' : 'auto', block: 'start' });
        });
    }, []);

    // Scroll-spy: highlight the section currently in view
    useEffect(() => {
        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) setActiveSection(entry.target.id);
                });
            },
            { rootMargin: '-90px 0px -55% 0px' }
        );
        DOC_SECTIONS.forEach(id => {
            const el = document.getElementById(id);
            if (el) observer.observe(el);
        });
        return () => observer.disconnect();
    }, []);

    // Deep links: /developers#guide-checkout opens the right tab — on first load
    // and whenever the hash changes (pasted link on same page, back/forward).
    useEffect(() => {
        const timers = [];
        const applyHash = () => {
            // Old per-language links (#guide-checkout-js / -py) map to the merged guide
            const key = window.location.hash.replace('#', '').replace(/-(js|py)$/, '');
            const item = ALL_NAV_ITEMS.find(i => i.key === key);
            if (!item) return;
            // Retry once after layout/animations settle so the jump lands accurately
            timers.push(setTimeout(() => navigateTo(item, false), 150));
            timers.push(setTimeout(() => navigateTo(item, false), 700));
        };
        applyHash();
        window.addEventListener('hashchange', applyHash);
        return () => {
            window.removeEventListener('hashchange', applyHash);
            timers.forEach(clearTimeout);
        };
    }, [navigateTo]);
    return (
        <CodeLangProvider>
        <div className="min-h-screen bg-[#0a0a0f] text-white">
            {/* Navigation */}
            <nav className="fixed top-0 left-0 right-0 z-50 backdrop-blur-xl bg-[#0a0a0f]/80 border-b border-white/5">
                <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
                    <div className="flex items-center gap-4">
                        <Link to="/" className="flex items-center gap-2">
                            <img src="/strapq-logo.png" alt="strapQ" className="w-7 h-7 object-contain" />
                            <span className="font-bold text-lg tracking-tight text-white">strapQ</span>
                        </Link>
                        <span className="text-gray-600 text-sm">/</span>
                        <span className="text-sm font-medium text-gray-400">Developers</span>
                    </div>
                    <div className="hidden md:flex items-center gap-6 text-sm text-gray-400">
                        <a href="#quickstart" className="hover:text-white transition-colors">Quickstart</a>
                        <a href="#api-reference" className="hover:text-white transition-colors">API Reference</a>
                        <a href="#examples" className="hover:text-white transition-colors">Examples</a>
                    </div>
                    <div className="flex items-center gap-3">
                        <Link to="/login">
                            <Button variant="ghost" size="sm" className="text-gray-400 hover:text-white">
                                Sign In
                            </Button>
                        </Link>
                        <Link to="/register">
                            <Button size="sm" className="bg-blue-600 hover:bg-blue-500 text-white rounded-lg">
                                Get API Keys
                            </Button>
                        </Link>
                    </div>
                </div>
            </nav>

            {/* Hero */}
            <section className="pt-32 pb-16 px-6 relative overflow-hidden">
                {/* Gradient orbs */}
                <div className="absolute top-20 left-1/4 w-[500px] h-[500px] bg-blue-600/10 rounded-full blur-[120px] pointer-events-none" />
                <div className="absolute bottom-0 right-1/4 w-[400px] h-[400px] bg-purple-600/8 rounded-full blur-[100px] pointer-events-none" />

                <motion.div className="max-w-4xl mx-auto text-center relative" {...fadeInUp}>
                    <Badge className="mb-6 bg-blue-500/10 text-blue-400 border-blue-500/20 px-3 py-1">
                        <Terminal className="w-3.5 h-3.5 mr-1.5" />
                        REST API v1 — 26 Endpoints
                    </Badge>
                    <h1 className="text-5xl md:text-6xl font-bold tracking-tight leading-[1.1] mb-6">
                        Ship, store, and track
                        <br />
                        <span className="bg-gradient-to-r from-blue-400 via-cyan-400 to-blue-500 bg-clip-text text-transparent">
                            with a single API
                        </span>
                    </h1>
                    <p className="text-lg text-gray-400 max-w-2xl mx-auto mb-10 leading-relaxed">
                        Integrate Africa's logistics infrastructure into your platform in minutes.
                        One API for shipments, warehouses, cold chain, fleet management, real-time tracking, and payments.
                        No SDK required — just REST.
                    </p>

                    {/* Quick start code snippet */}
                    <div className="max-w-2xl mx-auto text-left">
                        <CodeBlock
                            title="Create your first shipment — that's it"
                            code={`curl -X POST https://api.strapq.com/v1/shipments \\
  -H "X-API-Key: stpq_live_your_key_here" \\
  -H "Content-Type: application/json" \\
  -d '{
    "type": "delivery",
    "pickup": {
      "address": "12 Broad St, Lagos Island",
      "city": "Lagos",
      "contact_phone": "+2348012345678"
    },
    "delivery": {
      "address": "45 Allen Ave, Ikeja",
      "city": "Lagos",
      "contact_name": "Mrs Okafor",
      "contact_phone": "+2348098765432"
    },
    "items": [{"name": "Package", "quantity": 1, "weight_kg": 5.0}],
    "urgency": "instant",
    "metadata": {"your_order_id": "ORD-12345"}
  }'`}
                        />
                    </div>
                </motion.div>
            </section>

            {/* Why strapQ API */}
            <section className="py-20 px-6 border-t border-white/5">
                <motion.div
                    className="max-w-6xl mx-auto"
                    variants={staggerContainer}
                    initial="initial"
                    whileInView="animate"
                    viewport={{ once: true }}
                >
                    <motion.h2 {...fadeInUp} className="text-3xl font-bold text-center mb-4">
                        Built for developers who ship
                    </motion.h2>
                    <motion.p {...fadeInUp} className="text-gray-400 text-center mb-16 max-w-xl mx-auto">
                        Everything you need to add logistics to your platform — from a 5-line checkout integration to a full supply chain management system.
                    </motion.p>

                    <div className="grid md:grid-cols-3 gap-6">
                        {[
                            {
                                icon: <Zap className="w-5 h-5" />,
                                title: '5-Minute Integration',
                                desc: 'Get delivery quotes at checkout and create shipments with 2 API calls. No SDK, no library — just REST + JSON.',
                                color: 'from-amber-500/20 to-orange-500/20',
                                iconColor: 'text-amber-400',
                            },
                            {
                                icon: <Shield className="w-5 h-5" />,
                                title: 'Scoped API Keys',
                                desc: 'Fine-grained permissions per key. Give your frontend read-only tracking, backend full write, and a separate key for webhooks.',
                                color: 'from-emerald-500/20 to-green-500/20',
                                iconColor: 'text-emerald-400',
                            },
                            {
                                icon: <Webhook className="w-5 h-5" />,
                                title: 'Real-Time Webhooks',
                                desc: 'Subscribe to shipment.delivered, iot.alert, and 8 more events. HMAC-signed, auto-retries, health tracking.',
                                color: 'from-blue-500/20 to-cyan-500/20',
                                iconColor: 'text-blue-400',
                            },
                            {
                                icon: <Hash className="w-5 h-5" />,
                                title: 'Idempotency Keys',
                                desc: 'Send X-Idempotency-Key on any POST. Retries return the original response — no duplicate shipments, ever.',
                                color: 'from-purple-500/20 to-violet-500/20',
                                iconColor: 'text-purple-400',
                            },
                            {
                                icon: <MapPin className="w-5 h-5" />,
                                title: 'Live GPS Tracking',
                                desc: 'Real-time driver location, ETA, speed, heading. Embed tracking in your UI or push updates via webhooks.',
                                color: 'from-rose-500/20 to-pink-500/20',
                                iconColor: 'text-rose-400',
                            },
                            {
                                icon: <BarChart3 className="w-5 h-5" />,
                                title: 'Consistent JSON Envelope',
                                desc: 'Every response follows {ok, data, meta, error}. No surprises. Paginated lists, typed error codes, request IDs for support.',
                                color: 'from-cyan-500/20 to-teal-500/20',
                                iconColor: 'text-cyan-400',
                            },
                        ].map((feature, i) => (
                            <motion.div
                                key={i}
                                variants={fadeInUp}
                                className="p-6 rounded-xl border border-white/8 bg-white/[0.02] hover:bg-white/[0.04] transition-all group"
                            >
                                <div className={`w-10 h-10 rounded-lg bg-gradient-to-br ${feature.color} flex items-center justify-center mb-4 ${feature.iconColor}`}>
                                    {feature.icon}
                                </div>
                                <h3 className="font-semibold text-white mb-2">{feature.title}</h3>
                                <p className="text-sm text-gray-400 leading-relaxed">{feature.desc}</p>
                            </motion.div>
                        ))}
                    </div>
                </motion.div>
            </section>

            {/* ── Docs area: sticky sidebar + content ── */}
            <DocsMobileNav activeSection={activeSection} refTab={refTab} exTab={exTab} onNavigate={navigateTo} />
            <div className="max-w-[1440px] mx-auto lg:flex border-t border-white/5">
                <aside className="hidden lg:block w-72 shrink-0 border-r border-white/5">
                    <DocsSidebar activeSection={activeSection} refTab={refTab} exTab={exTab} onNavigate={navigateTo} />
                </aside>
                <div className="flex-1 min-w-0">

            {/* Quickstart Guide */}
            <section id="quickstart" className="py-20 px-6 bg-white/[0.01] scroll-mt-28 lg:scroll-mt-16">
                <div className="max-w-4xl mx-auto">
                    <motion.div {...fadeInUp} className="text-center mb-12">
                        <h2 className="text-3xl font-bold mb-4">Getting Started</h2>
                        <p className="text-gray-400">From sign-up to first shipment in 4 steps. No calls, no approvals.</p>
                    </motion.div>

                    <div className="space-y-3">
                        <QuickstartStep number="1" title="Create an account and get your API key" defaultOpen={true}>
                            <p className="text-sm text-gray-400 mb-4">
                                Sign up at <Link to="/register" className="text-blue-400 hover:underline">strapq.com/register</Link>.
                                Then go to <strong className="text-gray-300">Dashboard → Settings → API Keys</strong> and create a key.
                            </p>
                            <CodeBlock
                                title="Your API key looks like this"
                                code={`# Live key (for production)
stpq_live_a1b2c3d4e5f6g7h8i9j0...

# Test key (for development — no real charges)
stpq_test_a1b2c3d4e5f6g7h8i9j0...`}
                            />
                            <div className="mt-4 p-4 rounded-lg border border-blue-500/20 bg-blue-500/5">
                                <p className="text-sm text-blue-300/80">
                                    <strong>💡 Scopes:</strong> When creating a key, select only the scopes you need.
                                    For a basic checkout integration, you only need <code className="text-blue-400">shipments:write</code>, <code className="text-blue-400">rates:read</code>, and <code className="text-blue-400">tracking:read</code>.
                                </p>
                            </div>
                        </QuickstartStep>

                        <QuickstartStep number="2" title="Make your first API call">
                            <p className="text-sm text-gray-400 mb-4">
                                Every request needs the <code className="text-gray-300 bg-white/5 px-1.5 py-0.5 rounded">X-API-Key</code> header. That's it — no OAuth, no tokens to refresh.
                            </p>
                            <CodeTabs title="Test your key" snippets={FIRST_CALL} />
                        </QuickstartStep>

                        <QuickstartStep number="3" title="Create a shipment and track it">
                            <div className="space-y-4">
                                <CodeTabs title="1. Create shipment" snippets={CREATE_SHIPMENT} />
                                <CodeTabs title="2. Track the shipment" snippets={TRACK_SHIPMENT} />
                            </div>
                        </QuickstartStep>

                        <QuickstartStep number="4" title="Set up webhooks to get notified">
                            <p className="text-sm text-gray-400 mb-4">
                                Instead of polling for status updates, subscribe to events and we'll push them to your server.
                            </p>
                            <CodeTabs title="Subscribe to events" snippets={SUBSCRIBE_WEBHOOKS} />
                        </QuickstartStep>
                    </div>
                </div>
            </section>

            {/* API Reference */}
            <section className="py-20 px-6 border-t border-white/5 scroll-mt-28 lg:scroll-mt-16" id="api-reference">
                <div className="max-w-6xl mx-auto">
                    <motion.div {...fadeInUp} className="text-center mb-12">
                        <h2 className="text-3xl font-bold mb-4">API Reference</h2>
                        <p className="text-gray-400 max-w-xl mx-auto">
                            8 domains, 26 endpoints. One authentication model. Full logistics infrastructure.
                        </p>
                    </motion.div>

                    <Tabs value={refTab} onValueChange={setRefTab} className="w-full">
                        <TabsList className="flex flex-wrap gap-1 bg-white/5 border border-white/8 rounded-xl p-1.5 mb-8 w-fit mx-auto">
                            {[
                                { value: 'shipments', label: 'Shipments', icon: <Truck className="w-3.5 h-3.5" /> },
                                { value: 'tracking', label: 'Tracking', icon: <MapPin className="w-3.5 h-3.5" /> },
                                { value: 'rates', label: 'Rates', icon: <BarChart3 className="w-3.5 h-3.5" /> },
                                { value: 'storage', label: 'Storage', icon: <Warehouse className="w-3.5 h-3.5" /> },
                                { value: 'fleet', label: 'Fleet', icon: <Truck className="w-3.5 h-3.5" /> },
                                { value: 'accounts', label: 'Accounts', icon: <Wallet className="w-3.5 h-3.5" /> },
                                { value: 'webhooks', label: 'Webhooks', icon: <Webhook className="w-3.5 h-3.5" /> },
                                { value: 'auth', label: 'Auth & Errors', icon: <Key className="w-3.5 h-3.5" /> },
                            ].map(tab => (
                                <TabsTrigger
                                    key={tab.value}
                                    value={tab.value}
                                    className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg data-[state=active]:bg-blue-600 data-[state=active]:text-white text-gray-400"
                                >
                                    {tab.icon}
                                    {tab.label}
                                </TabsTrigger>
                            ))}
                        </TabsList>

                        {/* SHIPMENTS */}
                        <TabsContent value="shipments">
                            <div className="grid md:grid-cols-2 gap-8">
                                <div className="space-y-3">
                                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                                        <Truck className="w-5 h-5 text-blue-400" />
                                        Shipments
                                    </h3>
                                    <EndpointCard method="POST" path="/v1/shipments" description="Create a new shipment (delivery, storage, or bundled)" scopes="shipments:write" />
                                    <EndpointCard method="GET" path="/v1/shipments" description="List shipments with pagination and filters" scopes="shipments:read" />
                                    <EndpointCard method="GET" path="/v1/shipments/{id}" description="Get full shipment details + driver info" scopes="shipments:read" />
                                    <EndpointCard method="POST" path="/v1/shipments/{id}/cancel" description="Cancel a shipment (before in-transit)" scopes="shipments:write" />
                                    <EndpointCard method="GET" path="/v1/shipments/{id}/timeline" description="Get the full status change history" scopes="shipments:read" />

                                    <div className="p-4 rounded-lg border border-blue-500/20 bg-blue-500/5 mt-4">
                                        <p className="text-sm text-blue-300/80">
                                            <strong>🔑 Idempotency:</strong> Send <code className="text-blue-400">X-Idempotency-Key</code> header on POST to prevent duplicate shipments on retry. Keys are valid for 24 hours.
                                        </p>
                                    </div>
                                </div>
                                <div>
                                    <h4 className="text-sm font-medium text-gray-400 mb-3">Response Example</h4>
                                    <CodeBlock
                                        title="POST /v1/shipments → 200"
                                        code={`{
  "ok": true,
  "data": {
    "id": "ord_a1b2c3d4",
    "tracking_code": "STQ8FA2C1E9",
    "status": "matched",
    "type": "delivery",
    "pickup": {
      "city": "Lagos",
      "state": "Lagos"
    },
    "delivery": {
      "city": "Ikeja",
      "state": "Lagos"
    },
    "pricing": {
      "delivery_fee": 3500,
      "currency": "NGN"
    },
    "assigned_carrier": "FastLogistics NG",
    "metadata": {
      "your_order_id": "ORD-12345"
    }
  },
  "meta": {
    "request_id": "req_a1b2c3d4e5f6",
    "timestamp": "2026-10-02T19:00:00Z"
  }
}`}
                                    />
                                </div>
                            </div>
                            <IntegrationSnippet items={[
                                { title: 'Create a shipment', snippets: CREATE_SHIPMENT },
                                { title: 'List & cancel shipments', snippets: LIST_SHIPMENTS },
                            ]} />
                        </TabsContent>

                        {/* TRACKING */}
                        <TabsContent value="tracking">
                            <div className="grid md:grid-cols-2 gap-8">
                                <div className="space-y-3">
                                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                                        <MapPin className="w-5 h-5 text-emerald-400" />
                                        Tracking
                                    </h3>
                                    <EndpointCard method="GET" path="/v1/tracking/{code}" description="Real-time status, location, ETA, and driver info" scopes="tracking:read" />
                                    <EndpointCard method="GET" path="/v1/tracking/{code}/history" description="Full GPS location history (up to 200 points)" scopes="tracking:read" />

                                    <div className="p-4 rounded-lg border border-emerald-500/20 bg-emerald-500/5 mt-4">
                                        <p className="text-sm text-emerald-300/80">
                                            <strong>💡 Tip:</strong> Instead of polling, subscribe to <code className="text-emerald-400">tracking.location_update</code> and <code className="text-emerald-400">shipment.delivered</code> webhooks for real-time updates.
                                        </p>
                                    </div>
                                </div>
                                <div>
                                    <h4 className="text-sm font-medium text-gray-400 mb-3">Response Example</h4>
                                    <CodeBlock
                                        title="GET /v1/tracking/STQ8FA2C1E9 → 200"
                                        code={`{
  "ok": true,
  "data": {
    "tracking_code": "STQ8FA2C1E9",
    "status": "in_transit",
    "status_label": "In Transit",
    "current_location": {
      "lat": 6.5244,
      "lng": 3.3792,
      "speed_kmh": 45,
      "heading": 180,
      "updated_at": "2026-10-02T19:15:00Z"
    },
    "eta_minutes": 22,
    "driver": {
      "name": "Musa A.",
      "vehicle": "Toyota Hilux (Silver)",
      "rating": 4.7
    }
  }
}`}
                                    />
                                </div>
                            </div>
                            <IntegrationSnippet items={[{ title: 'Track a shipment', snippets: TRACK_SHIPMENT }]} />
                        </TabsContent>

                        {/* RATES */}
                        <TabsContent value="rates">
                            <div className="grid md:grid-cols-2 gap-8">
                                <div className="space-y-3">
                                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                                        <BarChart3 className="w-5 h-5 text-amber-400" />
                                        Rates
                                    </h3>
                                    <EndpointCard method="POST" path="/v1/rates/delivery" description="Get delivery rate quotes from all available carriers" scopes="rates:read" />
                                    <EndpointCard method="POST" path="/v1/rates/storage" description="Get storage facility pricing and availability" scopes="rates:read" />
                                    <div className="p-4 rounded-lg border border-amber-500/20 bg-amber-500/5 mt-4">
                                        <p className="text-sm text-amber-300/80">
                                            <strong>💡 Checkout flow:</strong> Call <code className="text-amber-400">/v1/rates/delivery</code> to show your customers live pricing at checkout. Then use the <code className="text-amber-400">carrier_id</code> when creating the shipment with <code className="text-amber-400">preferred_partner_id</code>.
                                        </p>
                                    </div>
                                </div>
                                <div>
                                    <h4 className="text-sm font-medium text-gray-400 mb-3">Response Example</h4>
                                    <CodeBlock
                                        title="POST /v1/rates/delivery → 200"
                                        code={`{
  "ok": true,
  "data": {
    "route": {
      "pickup": { "city": "Lagos" },
      "delivery": { "city": "Ibadan" }
    },
    "quotes": [
      {
        "carrier_id": "ptr_abc123",
        "carrier_name": "FastLogistics NG",
        "price": 4500,
        "currency": "NGN",
        "rating": 4.6
      },
      {
        "carrier_id": "ptr_def456",
        "carrier_name": "MoveIt Express",
        "price": 5200,
        "currency": "NGN",
        "rating": 4.8
      }
    ],
    "recommended": "ptr_abc123"
  }
}`}
                                    />
                                </div>
                            </div>
                            <IntegrationSnippet items={[{ title: 'Get delivery quotes', snippets: DELIVERY_RATES }]} />
                        </TabsContent>

                        {/* STORAGE */}
                        <TabsContent value="storage">
                            <div className="grid md:grid-cols-2 gap-8">
                                <div className="space-y-3">
                                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                                        <Warehouse className="w-5 h-5 text-purple-400" />
                                        Storage
                                    </h3>
                                    <EndpointCard method="GET" path="/v1/storage/facilities" description="Browse warehouses, cold stores, and fulfilment centres" scopes="storage:read" />
                                    <EndpointCard method="GET" path="/v1/storage/facilities/{id}" description="Facility details, pricing, and real-time capacity" scopes="storage:read" />
                                    <EndpointCard method="POST" path="/v1/storage/bookings" description="Book storage slots at a facility" scopes="storage:write" />
                                    <EndpointCard method="GET" path="/v1/storage/bookings" description="List your storage bookings" scopes="storage:read" />
                                    <EndpointCard method="GET" path="/v1/storage/bookings/{id}" description="Get booking details" scopes="storage:read" />
                                    <EndpointCard method="POST" path="/v1/storage/bookings/{id}/cancel" description="Cancel a storage booking, release slots" scopes="storage:write" />
                                    <div className="p-4 rounded-lg border border-purple-500/20 bg-purple-500/5 mt-4">
                                        <p className="text-sm text-purple-300/80">
                                            <strong>🌡️ Cold chain:</strong> Subscribe to <code className="text-purple-400">iot.alert</code> webhooks to get instant notifications when temperature or humidity thresholds are breached.
                                        </p>
                                    </div>
                                </div>
                                <div>
                                    <h4 className="text-sm font-medium text-gray-400 mb-3">Book Storage</h4>
                                    <CodeBlock
                                        title="POST /v1/storage/bookings → 200"
                                        code={`// Request:
{
  "facility_id": "ast_wh_abc123",
  "slots_needed": 10,
  "start_date": "2026-10-10T00:00:00Z",
  "duration_days": 30,
  "storage_category": "agricultural",
  "perishable_type": "non_perishable"
}

// Response:
{
  "ok": true,
  "data": {
    "id": "sb_xyz789",
    "asset_id": "ast_wh_abc123",
    "tracking_code": "STQ4B7C9E2F",
    "slots_booked": 10,
    "start_date": "2026-10-10T00:00:00+00:00",
    "end_date": "2026-11-09T00:00:00+00:00",
    "facility_name": "Apapa Dry Warehouse",
    "total_price": 150000,
    "currency": "NGN",
    "status": "active"
  }
}`}
                                    />
                                    <div className="mt-4">
                                        <CodeBlock
                                            title="Browse facilities with filters"
                                            code={`GET /v1/storage/facilities
  ?city=Lagos
  &type=cold_storage
  &perishable_type=perishable
  &min_slots=5
  &page=1
  &per_page=10`}
                                        />
                                    </div>
                                </div>
                            </div>
                            <IntegrationSnippet items={[{ title: 'Browse facilities & book slots', snippets: STORAGE_BOOKING }]} />
                        </TabsContent>

                        {/* FLEET */}
                        <TabsContent value="fleet">
                            <div className="grid md:grid-cols-2 gap-8">
                                <div className="space-y-3">
                                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                                        <Truck className="w-5 h-5 text-orange-400" />
                                        Fleet Management
                                    </h3>
                                    <EndpointCard method="GET" path="/v1/fleet/vehicles" description="List vehicles in your fleet" scopes="fleet:read" />
                                    <EndpointCard method="POST" path="/v1/fleet/vehicles" description="Register a new vehicle" scopes="fleet:write" />
                                    <EndpointCard method="GET" path="/v1/fleet/drivers" description="List drivers associated with your orders" scopes="fleet:read" />
                                    <EndpointCard method="GET" path="/v1/fleet/schedules" description="List your route schedules" scopes="fleet:read" />
                                    <EndpointCard method="POST" path="/v1/fleet/schedules" description="Create a recurring or one-time route schedule" scopes="fleet:write" />
                                </div>
                                <div>
                                    <h4 className="text-sm font-medium text-gray-400 mb-3">Register a Vehicle</h4>
                                    <CodeBlock
                                        title="POST /v1/fleet/vehicles"
                                        code={`// Request:
{
  "name": "Toyota Hilux — AB-123-XY",
  "type": "van",
  "plate_number": "AB-123-XY",
  "city": "Lagos",
  "state": "Lagos",
  "total_slots": 50
}

// Response:
{
  "ok": true,
  "data": {
    "id": "ast_v_abc123",
    "name": "Toyota Hilux — AB-123-XY",
    "type": "van",
    "plate_number": "AB-123-XY",
    "city": "Lagos",
    "status": "available",
    "total_slots": 50,
    "available_slots": 50
  }
}`}
                                    />
                                    <div className="mt-4">
                                        <CodeBlock
                                            title="Create a recurring route schedule"
                                            code={`// POST /v1/fleet/schedules
{
  "route_name": "Lagos → Ibadan Express",
  "origin_city": "Lagos",
  "origin_state": "Lagos",
  "destination_city": "Ibadan",
  "destination_state": "Oyo",
  "schedule_type": "recurring",
  "departure_time": "08:00",
  "days_of_week": [1, 3, 5],
  "total_slots": 30,
  "price_per_slot": 500,
  "vehicle_type": "truck"
}`}
                                        />
                                    </div>
                                </div>
                            </div>
                            <IntegrationSnippet items={[{ title: 'Register a vehicle', snippets: FLEET_VEHICLE }]} />
                        </TabsContent>

                        {/* ACCOUNTS */}
                        <TabsContent value="accounts">
                            <div className="grid md:grid-cols-2 gap-8">
                                <div className="space-y-3">
                                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                                        <Wallet className="w-5 h-5 text-green-400" />
                                        Accounts & Wallet
                                    </h3>
                                    <EndpointCard method="GET" path="/v1/accounts/balance" description="Get wallet balance and DVA (virtual account) details" scopes="accounts:read" />
                                    <EndpointCard method="GET" path="/v1/accounts/transactions" description="Paginated transaction history (credits + debits)" scopes="accounts:read" />

                                    <div className="p-4 rounded-lg border border-green-500/20 bg-green-500/5 mt-4">
                                        <p className="text-sm text-green-300/80">
                                            <strong>💰 DVA:</strong> Each account gets a dedicated virtual bank account. Any payment to that account auto-credits the strapQ wallet.
                                            Subscribe to <code className="text-green-400">payment.received</code> webhooks to track funding in real-time.
                                        </p>
                                    </div>
                                </div>
                                <div>
                                    <h4 className="text-sm font-medium text-gray-400 mb-3">Wallet Balance</h4>
                                    <CodeBlock
                                        title="GET /v1/accounts/balance → 200"
                                        code={`{
  "ok": true,
  "data": {
    "wallet_balance": 250000,
    "currency": "NGN",
    "dva": {
      "bank_name": "Wema Bank",
      "account_number": "7821234567",
      "account_name": "StrapQ/YourBusiness"
    }
  }
}`}
                                    />
                                    <div className="mt-4">
                                        <CodeBlock
                                            title="GET /v1/accounts/transactions?type=debit → 200"
                                            code={`{
  "ok": true,
  "data": [
    {
      "id": "txn_001",
      "type": "debit",
      "amount": 3500,
      "currency": "NGN",
      "description": "Delivery fee — STQ8FA2C1E9",
      "reference": "DEL-STQ8FA2C1E9",
      "balance_after": 246500,
      "created_at": "2026-10-02T19:30:00Z"
    }
  ],
  "meta": {
    "total": 47,
    "page": 1,
    "per_page": 20
  }
}`}
                                        />
                                    </div>
                                </div>
                            </div>
                            <IntegrationSnippet items={[{ title: 'Balance & transactions', snippets: ACCOUNT_BALANCE }]} />
                        </TabsContent>

                        {/* WEBHOOKS */}
                        <TabsContent value="webhooks">
                            <div className="grid md:grid-cols-2 gap-8">
                                <div className="space-y-3">
                                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                                        <Webhook className="w-5 h-5 text-cyan-400" />
                                        Webhooks
                                    </h3>
                                    <EndpointCard method="POST" path="/v1/webhooks" description="Create a webhook subscription" scopes="webhooks:manage" />
                                    <EndpointCard method="GET" path="/v1/webhooks" description="List your webhook subscriptions" scopes="webhooks:manage" />
                                    <EndpointCard method="DELETE" path="/v1/webhooks/{id}" description="Delete a webhook subscription" scopes="webhooks:manage" />
                                    <EndpointCard method="GET" path="/v1/webhooks/events" description="List all subscribable event types" scopes="webhooks:manage" />

                                    <h4 className="text-sm font-medium text-gray-300 mt-6 mb-2">Available Events</h4>
                                    <div className="grid grid-cols-2 gap-2">
                                        {[
                                            'shipment.created', 'shipment.matched',
                                            'shipment.in_transit', 'shipment.delivered',
                                            'shipment.cancelled', 'storage.booked',
                                            'tracking.location_update', 'iot.alert',
                                            'payment.received', 'storage.expired',
                                        ].map(event => (
                                            <code key={event} className="text-[11px] text-cyan-400/80 bg-cyan-500/5 border border-cyan-500/10 rounded px-2 py-1 font-mono">
                                                {event}
                                            </code>
                                        ))}
                                    </div>

                                    <div className="p-4 rounded-lg border border-cyan-500/20 bg-cyan-500/5 mt-4">
                                        <p className="text-sm text-cyan-300/80">
                                            <strong>🔒 Security:</strong> Every webhook is signed with HMAC-SHA256. Always verify the <code className="text-cyan-400">X-StrapQ-Signature</code> header before processing. Auto-disabled after 10 consecutive delivery failures.
                                        </p>
                                    </div>
                                </div>
                                <div>
                                    <h4 className="text-sm font-medium text-gray-400 mb-3">Webhook Payload</h4>
                                    <CodeBlock
                                        title="POST → your-url.com/webhook"
                                        code={`// Headers:
// X-StrapQ-Signature: sha256=a1b2c3...
// X-StrapQ-Event: shipment.delivered
// Content-Type: application/json

{
  "event": "shipment.delivered",
  "timestamp": "2026-10-02T19:30:00Z",
  "data": {
    "shipment_id": "ord_a1b2c3d4",
    "tracking_code": "STQ8FA2C1E9",
    "status": "delivered",
    "delivery_fee": 3500,
    "pickup_city": "Lagos",
    "delivery_city": "Ibadan"
  }
}`}
                                    />
                                    <div className="mt-4">
                                        <CodeTabs title="Verify signature" snippets={VERIFY_SIGNATURE} />
                                    </div>
                                </div>
                            </div>
                            <IntegrationSnippet items={[{ title: 'Subscribe to events', snippets: SUBSCRIBE_WEBHOOKS }]} />
                        </TabsContent>

                        {/* AUTH & ERRORS */}
                        <TabsContent value="auth">
                            <div className="grid md:grid-cols-2 gap-8">
                                <div>
                                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                                        <Key className="w-5 h-5 text-yellow-400" />
                                        Authentication
                                    </h3>
                                    <div className="space-y-4">
                                        <p className="text-sm text-gray-400 leading-relaxed">
                                            All API requests are authenticated with an API key sent in the <code className="text-gray-300 bg-white/5 px-1.5 py-0.5 rounded">X-API-Key</code> header.
                                            No OAuth, no token refresh, no session management.
                                        </p>
                                        <CodeBlock
                                            title="Authentication header"
                                            code={`curl https://api.strapq.com/v1/shipments \\
  -H "X-API-Key: stpq_live_abc123def456"

# Optional: Idempotency (for POST requests)
curl -X POST https://api.strapq.com/v1/shipments \\
  -H "X-API-Key: stpq_live_abc123def456" \\
  -H "X-Idempotency-Key: unique-order-id-123" \\
  -H "Content-Type: application/json" \\
  -d '{ ... }'`}
                                        />

                                        <h4 className="text-sm font-medium text-gray-300 mt-6 mb-2">Scopes</h4>
                                        <p className="text-sm text-gray-400 mb-3">
                                            Each API key has scopes that control what it can access.
                                            Create keys with minimal scopes for security.
                                        </p>

                                        <div className="space-y-2">
                                            {[
                                                { scope: 'shipments:read', desc: 'List and view shipment details' },
                                                { scope: 'shipments:write', desc: 'Create and cancel shipments' },
                                                { scope: 'tracking:read', desc: 'Track shipments and view GPS history' },
                                                { scope: 'rates:read', desc: 'Get delivery and storage quotes' },
                                                { scope: 'storage:read', desc: 'Browse facilities and bookings' },
                                                { scope: 'storage:write', desc: 'Book and cancel storage slots' },
                                                { scope: 'fleet:read', desc: 'List vehicles, drivers, schedules' },
                                                { scope: 'fleet:write', desc: 'Register vehicles, create schedules' },
                                                { scope: 'accounts:read', desc: 'View wallet balance and transactions' },
                                                { scope: 'webhooks:manage', desc: 'Create/delete webhook subscriptions' },
                                            ].map(s => (
                                                <div key={s.scope} className="flex items-start gap-3 text-sm">
                                                    <code className="text-[11px] text-yellow-400/80 bg-yellow-500/5 border border-yellow-500/10 rounded px-2 py-0.5 font-mono shrink-0 mt-0.5 min-w-[140px]">
                                                        {s.scope}
                                                    </code>
                                                    <span className="text-gray-500">{s.desc}</span>
                                                </div>
                                            ))}
                                        </div>
                                    </div>
                                </div>
                                <div>
                                    <h4 className="text-sm font-medium text-gray-400 mb-3">Rate Limiting</h4>
                                    <div className="p-5 rounded-xl border border-white/8 bg-white/[0.02] mb-6">
                                        <div className="flex items-center gap-3 mb-3">
                                            <Clock className="w-5 h-5 text-gray-500" />
                                            <span className="font-semibold text-white">60 requests/minute</span>
                                        </div>
                                        <p className="text-sm text-gray-400 leading-relaxed">
                                            Default rate limit per API key. When exceeded, returns <code className="text-gray-300">429 RATE_LIMITED</code>.
                                            Need higher limits? Contact us for enterprise pricing.
                                        </p>
                                    </div>

                                    <h4 className="text-sm font-medium text-gray-400 mb-3">Error Format</h4>
                                    <CodeBlock
                                        title="Error response"
                                        code={`{
  "ok": false,
  "error": {
    "code": "INSUFFICIENT_SCOPE",
    "message": "This API key lacks scope: shipments:write",
    "details": {
      "required": ["shipments:write"],
      "granted": ["shipments:read"]
    }
  },
  "meta": {
    "request_id": "req_x1y2z3",
    "timestamp": "2026-10-02T19:00:00Z"
  }
}`}
                                    />
                                    <h4 className="text-sm font-medium text-gray-400 mt-6 mb-3">Error Codes</h4>
                                    <div className="space-y-1.5">
                                        {[
                                            { code: 'INVALID_API_KEY', status: '401', desc: 'Key missing, invalid, or revoked' },
                                            { code: 'INSUFFICIENT_SCOPE', status: '403', desc: 'Key lacks required scope' },
                                            { code: 'RATE_LIMITED', status: '429', desc: 'Too many requests' },
                                            { code: 'NOT_FOUND', status: '404', desc: 'Resource doesn\'t exist' },
                                            { code: 'VALIDATION_ERROR', status: '422', desc: 'Bad request body or params' },
                                            { code: 'INSUFFICIENT_BALANCE', status: '402', desc: 'Wallet balance too low' },
                                            { code: 'INSUFFICIENT_CAPACITY', status: '400', desc: 'Not enough storage slots' },
                                            { code: 'SHIPMENT_NOT_CANCELLABLE', status: '409', desc: 'Already in transit/delivered' },
                                            { code: 'ALREADY_CANCELLED', status: '409', desc: 'Booking already cancelled' },
                                        ].map(e => (
                                            <div key={e.code} className="flex items-center gap-3 text-xs">
                                                <Badge variant="outline" className="text-[10px] border-gray-700 text-gray-500 font-mono w-8 justify-center shrink-0">
                                                    {e.status}
                                                </Badge>
                                                <code className="text-gray-400 font-mono min-w-[200px]">{e.code}</code>
                                                <span className="text-gray-600 hidden lg:inline">{e.desc}</span>
                                            </div>
                                        ))}
                                    </div>
                                </div>
                            </div>
                            <IntegrationSnippet items={[{ title: 'Minimal client with error handling', snippets: AUTH_AND_ERRORS }]} />
                        </TabsContent>
                    </Tabs>
                </div>
            </section>

            {/* Integration Examples */}
            <section id="examples" className="py-20 px-6 border-t border-white/5 bg-white/[0.01] scroll-mt-28 lg:scroll-mt-16">
                <div className="max-w-6xl mx-auto">
                    <motion.div {...fadeInUp} className="text-center mb-12">
                        <h2 className="text-3xl font-bold mb-4">Integration guides</h2>
                        <p className="text-gray-400">
                            Copy-paste patterns for the most common use cases — every guide in Node.js, Python, C# and Java.
                        </p>
                    </motion.div>

                    <Tabs value={exTab} onValueChange={setExTab} className="w-full">
                        <TabsList className="flex flex-wrap gap-1 bg-white/5 border border-white/8 rounded-xl p-1.5 mb-8 w-fit mx-auto">
                            {GUIDES.map(g => {
                                const GuideIcon = g.icon;
                                return (
                                    <TabsTrigger
                                        key={g.id}
                                        value={g.id}
                                        id={`guide-tab-${g.id}`}
                                        className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg data-[state=active]:bg-blue-600 data-[state=active]:text-white text-gray-400"
                                    >
                                        <GuideIcon className="w-3.5 h-3.5" />
                                        {g.label}
                                    </TabsTrigger>
                                );
                            })}
                        </TabsList>

                        {GUIDES.map(g => (
                            <TabsContent key={g.id} value={g.id}>
                                <motion.div
                                    initial={{ opacity: 0, y: 8 }}
                                    animate={{ opacity: 1, y: 0 }}
                                    transition={{ duration: 0.25 }}
                                    className="max-w-4xl mx-auto"
                                >
                                    <div className="mb-5 p-5 rounded-xl border border-white/8 bg-gradient-to-br from-white/[0.03] to-transparent">
                                        <h3 className="text-lg font-semibold text-white">{g.title}</h3>
                                        <p className="text-sm text-gray-400 mt-1.5 leading-relaxed">{g.description}</p>
                                        <div className="flex flex-wrap gap-1.5 mt-3">
                                            {g.endpoints.map(e => (
                                                <code key={e} className="text-[11px] text-blue-300/90 bg-blue-500/5 border border-blue-500/15 rounded px-2 py-0.5 font-mono">
                                                    {e}
                                                </code>
                                            ))}
                                        </div>
                                    </div>
                                    <CodeTabs title={g.title} snippets={g.snippets} />
                                </motion.div>
                            </TabsContent>
                        ))}
                    </Tabs>
                </div>
            </section>

                </div>
            </div>
            {/* ── End docs area ── */}

            {/* CTA */}
            <section className="py-20 px-6 border-t border-white/5">
                <div className="max-w-3xl mx-auto text-center">
                    <h2 className="text-3xl font-bold mb-4">Ready to build?</h2>
                    <p className="text-gray-400 mb-8 max-w-lg mx-auto">
                        Create an account, generate your API key, and start shipping in minutes.
                        No contracts, no minimums, no sales calls.
                    </p>
                    <div className="flex items-center justify-center gap-4">
                        <Link to="/register">
                            <Button size="lg" className="bg-blue-600 hover:bg-blue-500 text-white px-8 rounded-lg">
                                Get API Keys
                                <ArrowRight className="w-4 h-4 ml-2" />
                            </Button>
                        </Link>
                        <a href="#api-reference">
                            <Button size="lg" variant="outline" className="border-white/10 text-gray-300 hover:text-white hover:border-white/20 rounded-lg">
                                <BookOpen className="w-4 h-4 mr-2" />
                                Full Reference
                            </Button>
                        </a>
                    </div>
                </div>
            </section>

            {/* Footer */}
            <footer className="py-8 px-6 border-t border-white/5">
                <div className="max-w-6xl mx-auto flex items-center justify-between text-sm text-gray-600">
                    <div className="flex items-center gap-2">
                        <img src="/strapq-logo.png" alt="strapQ" className="w-5 h-5 object-contain opacity-50" />
                        <span>© 2026 strapQ. Digital infrastructure for logistics.</span>
                    </div>
                    <div className="flex items-center gap-4">
                        <Link to="/" className="hover:text-gray-400 transition-colors">Home</Link>
                        <Link to="/register" className="hover:text-gray-400 transition-colors">Sign Up</Link>
                    </div>
                </div>
            </footer>
        </div>
        </CodeLangProvider>
    );
}
