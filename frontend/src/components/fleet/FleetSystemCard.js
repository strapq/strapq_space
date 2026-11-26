import { useCallback, useEffect, useState } from "react";
import axios from "axios";
import { toast } from "sonner";
import { Link } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Plug, Smartphone, Server, Shuffle, KeyRound, Webhook, Send, Copy, Loader2, Trash2, ChevronDown, Users, MapPin,
} from "lucide-react";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const MODES = [
  { id: "strapq_app", icon: Smartphone, title: "strapQ app", hint: "Your drivers get jobs in the strapQ driver app." },
  { id: "own_system", icon: Server, title: "My system", hint: "Jobs go to your fleet software. You assign the driver." },
  { id: "hybrid", icon: Shuffle, title: "Both", hint: "App and your system at once. First to claim wins." },
];

const errText = (e, fallback) => {
  const d = e?.response?.data?.detail;
  return (typeof d === "string" ? d : d?.message) || fallback;
};

const ago = (iso) => {
  if (!iso) return "never";
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  if (m < 1440) return `${Math.round(m / 60)} h ago`;
  return `${Math.round(m / 1440)} d ago`;
};

const copy = (text, label) => {
  navigator.clipboard?.writeText(text).then(() => toast.success(`${label} copied`), () => toast.error("Copy failed"));
};

function Secret({ label, value, onDone }) {
  return (
    <div className="rounded-md border border-amber-200 bg-amber-50 p-3 space-y-2">
      <p className="text-xs font-medium text-amber-800">{label}. Copy it now, it won't be shown again.</p>
      <div className="flex gap-2">
        <code className="flex-1 truncate rounded bg-white px-2 py-1.5 text-xs border">{value}</code>
        <Button size="sm" variant="outline" onClick={() => copy(value, label)}><Copy className="w-3.5 h-3.5" /></Button>
        <Button size="sm" variant="ghost" onClick={onDone}>Done</Button>
      </div>
    </div>
  );
}

/**
 * Logistics company: connect an existing fleet-management system (Onfleet, Tookan, in-house…).
 * Pick how jobs reach drivers, create an API key, set the webhook, send a test job.
 */
export function FleetSystemCard() {
  const { user } = useAuth();
  const isCompany = ["provider", "logistics"].includes(user?.active_role);
  const [info, setInfo] = useState(null);
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState("");
  const [newKey, setNewKey] = useState(null);
  const [newSecret, setNewSecret] = useState(null);

  const load = useCallback(async () => {
    try {
      const r = await axios.get(`${API}/fleet-integration`);
      setInfo(r.data);
      setUrl(r.data.webhook?.is_active ? r.data.webhook.url : "");
      if (r.data.dispatch_mode !== "strapq_app") setOpen(true);
    } catch {
      setInfo(null);  // no carrier listing yet: card stays hidden
    }
  }, []);

  useEffect(() => { if (isCompany) load(); }, [isCompany, load]);

  if (!isCompany || !info) return null;

  const save = async (patch, what) => {
    setBusy(what);
    try {
      const r = await axios.put(`${API}/fleet-integration`, patch);
      setInfo(r.data);
      if (r.data.webhook_secret) setNewSecret(r.data.webhook_secret);
      toast.success(what === "mode" ? "Dispatch mode updated" : "Webhook saved");
    } catch (e) { toast.error(errText(e, "Couldn't save")); }
    finally { setBusy(""); }
  };

  const createKey = async () => {
    setBusy("key");
    try {
      const r = await axios.post(`${API}/fleet-integration/key`, { name: "Fleet system" });
      setNewKey(r.data.key);
      load();
    } catch (e) { toast.error(errText(e, "Couldn't create key")); }
    finally { setBusy(""); }
  };

  const revokeKey = async (id) => {
    if (!window.confirm("Revoke this key? Your fleet system will stop working until you add a new one.")) return;
    try { await axios.delete(`${API}/fleet-integration/key/${id}`); toast.success("Key revoked"); load(); }
    catch (e) { toast.error(errText(e, "Couldn't revoke")); }
  };

  const sendTest = async () => {
    setBusy("test");
    try {
      const r = await axios.post(`${API}/fleet-integration/test`);
      if (r.data.delivered) toast.success(`Test job delivered (HTTP ${r.data.status_code})`);
      else toast.error(`Your endpoint didn't accept it${r.data.status_code ? ` (HTTP ${r.data.status_code})` : ""}`);
      load();
    } catch (e) { toast.error(errText(e, "Test failed")); }
    finally { setBusy(""); }
  };

  const mode = info.dispatch_mode;
  const hook = info.webhook;
  const hookOk = hook?.is_active && (hook.last_status_code == null || (hook.last_status_code >= 200 && hook.last_status_code < 300));

  return (
    <Card className="rounded-sm overflow-hidden" id="fleet-system-card">
      <button
        type="button"
        id="fleet-system-toggle"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center gap-3 p-4 text-left hover:bg-muted/40 transition-colors"
      >
        <div className="w-10 h-10 rounded-sm bg-gradient-to-br from-violet-100 to-sky-100 flex items-center justify-center">
          <Plug className="w-5 h-5 text-violet-600" />
        </div>
        <div className="flex-1 min-w-0">
          <p className="font-heading font-semibold">Connect your fleet system</p>
          <p className="text-xs text-muted-foreground truncate">
            Already use Onfleet, Tookan or your own software? Let it take strapQ jobs.
          </p>
        </div>
        <Badge variant="outline" className="hidden sm:inline-flex text-xs">
          {MODES.find((m) => m.id === mode)?.title}
        </Badge>
        <ChevronDown className={`w-4 h-4 text-muted-foreground transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <CardContent className="space-y-5 pt-0 pb-5 animate-in fade-in slide-in-from-top-1">
          {/* How jobs reach drivers */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            {MODES.map(({ id, icon: Icon, title, hint }) => {
              const on = mode === id;
              return (
                <button
                  key={id}
                  id={`dispatch-mode-${id}`}
                  type="button"
                  disabled={busy === "mode"}
                  onClick={() => !on && save({ dispatch_mode: id }, "mode")}
                  className={`rounded-md border p-3 text-left transition-all ${on
                    ? "border-violet-500 bg-violet-50 ring-1 ring-violet-500"
                    : "hover:border-violet-300 hover:-translate-y-0.5"}`}
                >
                  <div className="flex items-center gap-2 font-medium text-sm">
                    <Icon className={`w-4 h-4 ${on ? "text-violet-600" : "text-muted-foreground"}`} /> {title}
                  </div>
                  <p className="text-xs text-muted-foreground mt-1">{hint}</p>
                </button>
              );
            })}
          </div>

          {mode !== "strapq_app" && (
            <>
              {/* 1. API key */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-medium flex items-center gap-2"><KeyRound className="w-4 h-4" /> 1. API key</p>
                  <Button size="sm" variant="outline" id="fms-create-key" onClick={createKey} disabled={busy === "key"}>
                    {busy === "key" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : "New key"}
                  </Button>
                </div>
                {newKey && <Secret label="API key" value={newKey} onDone={() => setNewKey(null)} />}
                {info.api_keys.length === 0 && !newKey && (
                  <p className="text-xs text-muted-foreground">Your system uses this key to sync drivers and assign jobs.</p>
                )}
                {info.api_keys.map((k) => (
                  <div key={k.id} className="flex items-center justify-between rounded-md border px-3 py-2 text-xs">
                    <span>{k.name} · used {ago(k.last_used_at)}</span>
                    <button type="button" onClick={() => revokeKey(k.id)} className="text-muted-foreground hover:text-red-600">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>

              {/* 2. Webhook */}
              <div className="space-y-2">
                <p className="text-sm font-medium flex items-center gap-2">
                  <Webhook className="w-4 h-4" /> 2. Where should we send new jobs?
                  {hook?.is_active && <span className={`w-2 h-2 rounded-full ${hookOk ? "bg-emerald-500" : "bg-red-500"}`} />}
                </p>
                <div className="flex gap-2">
                  <Input
                    id="fms-webhook-url"
                    placeholder="https://your-system.com/strapq/webhook"
                    value={url}
                    onChange={(e) => setUrl(e.target.value)}
                    className="rounded-sm"
                  />
                  <Button
                    id="fms-save-webhook"
                    onClick={() => save({ webhook_url: url }, "hook")}
                    disabled={busy === "hook" || url === (hook?.is_active ? hook.url : "")}
                  >
                    {busy === "hook" ? <Loader2 className="w-4 h-4 animate-spin" /> : "Save"}
                  </Button>
                </div>
                {newSecret && <Secret label="Signing secret" value={newSecret} onDone={() => setNewSecret(null)} />}
                <p className="text-xs text-muted-foreground">
                  We sign every call with <code>X-StrapQ-Signature</code>. No webhook? Poll <code>GET /v1/dispatch/jobs</code> instead.
                </p>
              </div>

              {/* 3. Test + health */}
              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" variant="secondary" id="fms-send-test" onClick={sendTest} disabled={busy === "test" || !hook?.is_active}>
                  {busy === "test" ? <Loader2 className="w-3.5 h-3.5 animate-spin mr-1" /> : <Send className="w-3.5 h-3.5 mr-1" />}
                  3. Send test job
                </Button>
                <Badge variant="outline" className="text-xs gap-1"><Users className="w-3 h-3" />{info.sync.linked} synced · {info.sync.fms_only} system-only</Badge>
                <Badge variant="outline" className="text-xs gap-1"><MapPin className="w-3 h-3" />last ping {ago(info.sync.last_location_at)}</Badge>
                <Link to="/developers" className="text-xs text-violet-600 hover:underline ml-auto">API guide →</Link>
              </div>

              {info.recent_deliveries.length > 0 && (
                <div className="rounded-md bg-muted/40 p-2 space-y-1">
                  {info.recent_deliveries.map((d, i) => (
                    <div key={i} className="flex items-center gap-2 text-xs">
                      <span className={`w-1.5 h-1.5 rounded-full ${d.delivered ? "bg-emerald-500" : "bg-red-500"}`} />
                      <span className="font-mono">{d.event}</span>
                      <span className="text-muted-foreground">HTTP {d.status_code || "-"} · {ago(d.at)}</span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </CardContent>
      )}
    </Card>
  );
}
