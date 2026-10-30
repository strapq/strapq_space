import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { Check, Copy } from 'lucide-react';

// ── Supported languages (order = tab order) ──
export const CODE_LANGS = [
    { id: 'node', label: 'Node.js', dot: 'bg-[#8cc84b]' },
    { id: 'python', label: 'Python', dot: 'bg-[#4b8bbe]' },
    { id: 'csharp', label: 'C#', dot: 'bg-[#a179dc]' },
    { id: 'java', label: 'Java', dot: 'bg-[#f89820]' },
];

const STORAGE_KEY = 'strapq.docs.lang';
const DEFAULT_LANG = 'node';

const CodeLangContext = createContext({ lang: DEFAULT_LANG, setLang: () => {} });

/**
 * One language choice for the whole docs page (Stripe-style): picking Python in
 * any snippet switches every snippet to Python, and the choice is remembered.
 */
export function CodeLangProvider({ children }) {
    const [lang, setLangState] = useState(() => {
        try {
            const saved = window.localStorage.getItem(STORAGE_KEY);
            return CODE_LANGS.some(l => l.id === saved) ? saved : DEFAULT_LANG;
        } catch {
            return DEFAULT_LANG;
        }
    });

    const setLang = useCallback((next) => {
        setLangState(next);
        try { window.localStorage.setItem(STORAGE_KEY, next); } catch { /* private mode */ }
    }, []);

    const value = useMemo(() => ({ lang, setLang }), [lang, setLang]);
    return <CodeLangContext.Provider value={value}>{children}</CodeLangContext.Provider>;
}

export const useCodeLang = () => useContext(CodeLangContext);

const snippetOf = (snippets, lang) => {
    const s = snippets?.[lang];
    if (!s) return { code: '', label: null };
    return typeof s === 'string' ? { code: s, label: null } : s;
};

/**
 * Code sample with Node.js / Python / C# / Java tabs and a copy button.
 *   snippets = { node: '...', python: { code: '...', label: 'Flask' }, csharp, java }
 */
export function CodeTabs({ title, snippets, className = '' }) {
    const { lang, setLang } = useCodeLang();
    const [copied, setCopied] = useState(false);
    const uid = useId();
    const tabRefs = useRef({});

    const available = CODE_LANGS.filter(l => snippets?.[l.id]);
    const active = available.some(l => l.id === lang) ? lang : available[0]?.id;
    const { code, label } = snippetOf(snippets, active);

    useEffect(() => {
        if (!copied) return undefined;
        const t = setTimeout(() => setCopied(false), 2000);
        return () => clearTimeout(t);
    }, [copied]);

    const copy = () => {
        navigator.clipboard?.writeText(code);
        setCopied(true);
    };

    // Arrow-key navigation between tabs (WAI-ARIA tabs pattern)
    const onKeyDown = (e) => {
        const idx = available.findIndex(l => l.id === active);
        let next = null;
        if (e.key === 'ArrowRight') next = available[(idx + 1) % available.length];
        if (e.key === 'ArrowLeft') next = available[(idx - 1 + available.length) % available.length];
        if (next) {
            e.preventDefault();
            setLang(next.id);
            tabRefs.current[next.id]?.focus();
        }
    };

    if (!available.length) return null;

    return (
        <div className={`rounded-xl overflow-hidden border border-white/10 bg-[#0d1117] shadow-[0_0_0_1px_rgba(255,255,255,0.02),0_20px_40px_-20px_rgba(0,0,0,0.6)] ${className}`}>
            <div className="flex items-center justify-between gap-3 bg-white/[0.03] border-b border-white/10 pl-2 pr-3">
                <div role="tablist" aria-label={title ? `${title} language` : 'Code language'} className="flex items-stretch overflow-x-auto docs-sidebar-scroll" onKeyDown={onKeyDown}>
                    {available.map(l => {
                        const selected = l.id === active;
                        return (
                            <button
                                key={l.id}
                                ref={el => { tabRefs.current[l.id] = el; }}
                                role="tab"
                                id={`${uid}-tab-${l.id}`}
                                aria-selected={selected}
                                aria-controls={`${uid}-panel`}
                                tabIndex={selected ? 0 : -1}
                                onClick={() => setLang(l.id)}
                                className={`relative flex items-center gap-1.5 px-3 py-2.5 text-xs font-medium whitespace-nowrap transition-colors ${selected ? 'text-white' : 'text-gray-500 hover:text-gray-300'}`}
                            >
                                <span className={`w-1.5 h-1.5 rounded-full ${l.dot} ${selected ? 'opacity-100' : 'opacity-50'}`} />
                                {l.label}
                                {selected && (
                                    <motion.span
                                        layoutId={`${uid}-underline`}
                                        className="absolute left-2 right-2 -bottom-px h-0.5 rounded-full bg-gradient-to-r from-blue-400 to-cyan-400"
                                        transition={{ type: 'spring', stiffness: 500, damping: 40 }}
                                    />
                                )}
                            </button>
                        );
                    })}
                </div>
                <div className="flex items-center gap-3 shrink-0">
                    {(label || title) && (
                        <span className="hidden sm:inline text-[11px] text-gray-500 font-mono truncate max-w-[260px]">
                            {label ? `${title ? `${title} · ` : ''}${label}` : title}
                        </span>
                    )}
                    <button
                        onClick={copy}
                        className="flex items-center gap-1 text-xs text-gray-400 hover:text-white transition-colors"
                        aria-label="Copy code"
                    >
                        {copied ? <Check className="w-3.5 h-3.5 text-green-400" /> : <Copy className="w-3.5 h-3.5" />}
                        {copied ? 'Copied' : 'Copy'}
                    </button>
                </div>
            </div>
            <motion.pre
                key={active}
                id={`${uid}-panel`}
                role="tabpanel"
                aria-labelledby={`${uid}-tab-${active}`}
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ duration: 0.18 }}
                className="p-4 overflow-x-auto text-sm leading-relaxed max-h-[640px]"
            >
                <code className="text-gray-300 font-mono">{code}</code>
            </motion.pre>
        </div>
    );
}

/** Compact page-level language picker (sidebar / mobile bar). */
export function CodeLangSwitcher({ className = '' }) {
    const { lang, setLang } = useCodeLang();
    return (
        <div className={className}>
            <p className="text-[11px] uppercase tracking-wider text-gray-500 mb-2">Code samples in</p>
            <div className="grid grid-cols-4 gap-1 p-1 rounded-lg bg-white/5 border border-white/8">
                {CODE_LANGS.map(l => (
                    <button
                        key={l.id}
                        id={`docs-lang-${l.id}`}
                        onClick={() => setLang(l.id)}
                        aria-pressed={lang === l.id}
                        className={`text-[11px] py-1.5 rounded-md font-medium transition-all ${lang === l.id ? 'bg-blue-600 text-white shadow' : 'text-gray-400 hover:text-white'}`}
                    >
                        {l.label === 'Node.js' ? 'Node' : l.label}
                    </button>
                ))}
            </div>
        </div>
    );
}

export default CodeTabs;
