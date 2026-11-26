import { useCallback, useEffect, useState } from "react";
import axios from "axios";
import { toast } from "sonner";
import { useAuth } from "@/contexts/AuthContext";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Slider } from "@/components/ui/slider";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Link } from "react-router-dom";
import { Users, UserPlus, Loader2, MessageSquareMore, Layers, Copy, Star, Building2 } from "lucide-react";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUS = {
  online: { label: "Available", dot: "bg-emerald-500", text: "text-emerald-700" },
  busy: { label: "On trip", dot: "bg-amber-500", text: "text-amber-700" },
  away: { label: "Away", dot: "bg-slate-400", text: "text-slate-600" },
  offline: { label: "Offline", dot: "bg-slate-300", text: "text-muted-foreground" },
};

const errText = (e, fallback) => {
  const d = e?.response?.data?.detail;
  return (typeof d === "string" ? d : d?.message) || fallback;
};

/**
 * Logistics company: how its drivers take jobs (negotiation, price cap, orders per driver),
 * plus the managed-driver roster and invites.
 */
export function DriversDispatchPanel() {
  const { user } = useAuth();
  const isCompany = ["provider", "logistics"].includes(user?.active_role);
  const [settings, setSettings] = useState(null);
  const [draft, setDraft] = useState(null);
  const [notPartner, setNotPartner] = useState(false);
  const [drivers, setDrivers] = useState([]);
  const [saving, setSaving] = useState(false);
  const [inviteOpen, setInviteOpen] = useState(false);
  const [invite, setInvite] = useState({ full_name: "", email: "", phone: "" });
  const [inviting, setInviting] = useState(false);
  const [inviteLink, setInviteLink] = useState(null);

  const load = useCallback(async () => {
    const [s, d] = await Promise.allSettled([
      axios.get(`${API}/logistics-partners/me`),
      axios.get(`${API}/fleet/drivers`),
    ]);
    if (s.status === "fulfilled") {
      setSettings(s.value.data);
      setDraft(s.value.data);
      setNotPartner(false);
    } else if (s.reason?.response?.status === 404) {
      setNotPartner(true);
    }
    if (d.status === "fulfilled") setDrivers(d.value.data.drivers || []);
  }, []);

  useEffect(() => { if (isCompany) load(); }, [load, isCompany]);

  const dirty = settings && draft && (
    draft.allow_driver_negotiation !== settings.allow_driver_negotiation ||
    draft.negotiation_max_markup_pct !== settings.negotiation_max_markup_pct ||
    draft.max_orders_per_driver !== settings.max_orders_per_driver
  );

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await axios.put(`${API}/logistics-partners/me/dispatch-settings`, {
        allow_driver_negotiation: draft.allow_driver_negotiation,
        negotiation_max_markup_pct: draft.negotiation_max_markup_pct,
        max_orders_per_driver: draft.max_orders_per_driver,
      });
      setSettings(data);
      setDraft(data);
      toast.success("Dispatch settings saved — applies to all your drivers");
      load();
    } catch (e) {
      toast.error(errText(e, "Could not save settings"));
    } finally {
      setSaving(false);
    }
  };

  const sendInvite = async (e) => {
    e.preventDefault();
    setInviting(true);
    try {
      const { data } = await axios.post(`${API}/fleet/invite-driver`, invite);
      setInviteLink(`${window.location.origin}${data.invitation_link}`);
      toast.success(`Invite created for ${invite.full_name} (${data.fleet_id})`);
      setInvite({ full_name: "", email: "", phone: "" });
      load();
    } catch (err) {
      toast.error(errText(err, "Could not invite driver"));
    } finally {
      setInviting(false);
    }
  };

  const online = drivers.filter((d) => d.driver_status === "online").length;
  const exampleFee = 5000;

  if (!isCompany) return null;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6" data-testid="drivers-dispatch-panel">
      {/* Dispatch rules */}
      <Card className="rounded-sm lg:col-span-2 overflow-hidden">
        <div className="h-1 bg-gradient-to-r from-violet-500 via-fuchsia-500 to-emerald-500" />
        <CardHeader className="pb-3">
          <CardTitle className="font-heading text-lg">How your drivers take jobs</CardTitle>
          {settings && (
            <p className="text-xs text-muted-foreground flex items-center gap-2">
              {settings.business_name}
              <Link to="/partner-onboarding" className="text-primary hover:underline inline-flex items-center gap-1" data-testid="edit-carrier-listing-link">
                <Building2 className="w-3 h-3" /> Edit listing
              </Link>
            </p>
          )}
        </CardHeader>
        <CardContent className="space-y-5">
          {notPartner ? (
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">
                Create your carrier listing to appear in the “Logistics company” delivery option and set dispatch rules.
              </p>
              <Button asChild size="sm" className="rounded-sm">
                <Link to="/partner-onboarding" data-testid="create-carrier-listing-link">
                  <Building2 className="w-4 h-4 mr-1.5" /> Create carrier listing
                </Link>
              </Button>
            </div>
          ) : !draft ? (
            <div className="h-40 bg-muted rounded-sm animate-pulse" />
          ) : (
            <>
              <label className="flex items-start justify-between gap-3 cursor-pointer">
                <span>
                  <span className="flex items-center gap-1.5 font-medium text-sm">
                    <MessageSquareMore className="w-4 h-4 text-violet-600" /> Drivers can negotiate
                  </span>
                  <span className="text-xs text-muted-foreground">Let drivers counter the merchant’s price on your jobs.</span>
                </span>
                <Switch
                  checked={!!draft.allow_driver_negotiation}
                  onCheckedChange={(v) => setDraft((d) => ({ ...d, allow_driver_negotiation: v }))}
                  data-testid="setting-allow-negotiation"
                />
              </label>

              <div className={`space-y-2 transition-opacity ${draft.allow_driver_negotiation ? "" : "opacity-40 pointer-events-none"}`}>
                <div className="flex justify-between text-sm">
                  <span className="font-medium">Max counter above your rate</span>
                  <span className="font-heading font-bold text-violet-700" data-testid="setting-markup-value">+{draft.negotiation_max_markup_pct}%</span>
                </div>
                <Slider
                  min={0} max={100} step={5}
                  value={[draft.negotiation_max_markup_pct]}
                  onValueChange={([v]) => setDraft((d) => ({ ...d, negotiation_max_markup_pct: v }))}
                />
                <p className="text-xs text-muted-foreground">
                  e.g. a ₦{exampleFee.toLocaleString()} job → drivers can ask up to ₦{Math.round(exampleFee * (1 + draft.negotiation_max_markup_pct / 100)).toLocaleString()}
                </p>
              </div>

              <div className="flex items-center justify-between">
                <span>
                  <span className="flex items-center gap-1.5 font-medium text-sm">
                    <Layers className="w-4 h-4 text-emerald-600" /> Orders per driver
                  </span>
                  <span className="text-xs text-muted-foreground">Most jobs a driver can carry at once.</span>
                </span>
                <div className="flex items-center gap-2">
                  <Button size="icon" variant="outline" className="h-8 w-8 rounded-full" disabled={draft.max_orders_per_driver <= 1}
                    onClick={() => setDraft((d) => ({ ...d, max_orders_per_driver: d.max_orders_per_driver - 1 }))}>−</Button>
                  <span className="w-5 text-center font-heading font-bold" data-testid="setting-max-orders">{draft.max_orders_per_driver}</span>
                  <Button size="icon" variant="outline" className="h-8 w-8 rounded-full" disabled={draft.max_orders_per_driver >= 5}
                    onClick={() => setDraft((d) => ({ ...d, max_orders_per_driver: d.max_orders_per_driver + 1 }))}>+</Button>
                </div>
              </div>

              <Button className="w-full rounded-sm" disabled={!dirty || saving} onClick={save} data-testid="save-dispatch-settings">
                {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : dirty ? "Save changes" : "Saved"}
              </Button>
            </>
          )}
        </CardContent>
      </Card>

      {/* Managed drivers */}
      <Card className="rounded-sm lg:col-span-3">
        <CardHeader className="pb-3 flex flex-row items-center justify-between space-y-0">
          <div>
            <CardTitle className="font-heading text-lg flex items-center gap-2"><Users className="w-5 h-5" /> Your drivers</CardTitle>
            <p className="text-xs text-muted-foreground">{online} of {drivers.length} available now · only they get your company’s jobs</p>
          </div>
          <Button size="sm" className="rounded-sm bg-emerald-600 hover:bg-emerald-700" onClick={() => { setInviteLink(null); setInviteOpen(true); }} data-testid="invite-driver-btn">
            <UserPlus className="w-4 h-4 mr-1.5" /> Invite
          </Button>
        </CardHeader>
        <CardContent>
          {drivers.length === 0 ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              <Users className="w-10 h-10 mx-auto mb-3 opacity-40" />
              No drivers yet. Invite your riders so merchants who pick your company are matched to them.
            </div>
          ) : (
            <div className="divide-y">
              {drivers.map((d) => {
                const st = STATUS[d.driver_status] || STATUS.offline;
                const cap = Math.min(d.max_active_orders || 1, settings?.max_orders_per_driver || 5);
                return (
                  <div key={d.id} className="py-3 flex items-center gap-3" data-testid={`fleet-driver-${d.id}`}>
                    <div className="relative w-10 h-10 rounded-full bg-gradient-to-br from-violet-100 to-emerald-100 flex items-center justify-center text-sm font-semibold text-violet-700 shrink-0">
                      {(d.full_name || "?").split(" ").map((p) => p[0]).slice(0, 2).join("")}
                      <span className={`absolute -bottom-0.5 -right-0.5 w-3 h-3 rounded-full ring-2 ring-white ${st.dot}`} />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-medium text-sm truncate">{d.full_name}</span>
                        {d.fleet_id && <code className="text-[10px] bg-muted px-1.5 rounded">{d.fleet_id}</code>}
                        {!d.invitation_accepted && d.fleet_id && <Badge variant="outline" className="text-[10px]">Invite pending</Badge>}
                      </div>
                      <div className="text-xs text-muted-foreground flex items-center gap-2 flex-wrap">
                        <span className={st.text}>{st.label}</span>
                        {d.current_city && <span>· {d.current_city}</span>}
                        <span>· {d.total_trips} trips</span>
                        {d.rating ? <span className="inline-flex items-center gap-0.5">· <Star className="w-3 h-3 fill-yellow-400 text-yellow-400" />{Number(d.rating).toFixed(1)}</span> : null}
                      </div>
                    </div>
                    <div className="text-right shrink-0">
                      <div className="font-heading font-bold text-sm">{d.active_orders}/{cap}</div>
                      <div className="text-[10px] text-muted-foreground">active</div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <Dialog open={inviteOpen} onOpenChange={setInviteOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="font-heading">Invite a driver</DialogTitle>
            <DialogDescription>They’ll join your fleet and only receive your company’s jobs.</DialogDescription>
          </DialogHeader>
          {inviteLink ? (
            <div className="space-y-3">
              <p className="text-sm">Share this link with your driver to finish joining:</p>
              <div className="flex gap-2">
                <Input readOnly value={inviteLink} className="rounded-sm text-xs" />
                <Button variant="outline" className="rounded-sm" onClick={() => { navigator.clipboard?.writeText(inviteLink); toast.success("Link copied"); }}>
                  <Copy className="w-4 h-4" />
                </Button>
              </div>
              <Button className="w-full rounded-sm" variant="outline" onClick={() => setInviteLink(null)}>Invite another</Button>
            </div>
          ) : (
            <form onSubmit={sendInvite} className="space-y-3">
              {[["Full name", "full_name", "text", "Kunle Adeyemi"], ["Email", "email", "email", "rider@example.com"], ["Phone", "phone", "tel", "0803 000 0000"]].map(([label, key, type, ph]) => (
                <div key={key} className="space-y-1.5">
                  <Label>{label}</Label>
                  <Input required type={type} placeholder={ph} value={invite[key]}
                    onChange={(e) => setInvite((v) => ({ ...v, [key]: e.target.value }))} className="rounded-sm" data-testid={`invite-${key}`} />
                </div>
              ))}
              <Button type="submit" className="w-full rounded-sm bg-emerald-600 hover:bg-emerald-700" disabled={inviting} data-testid="send-invite-btn">
                {inviting ? <Loader2 className="w-4 h-4 animate-spin" /> : "Create invite"}
              </Button>
            </form>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default DriversDispatchPanel;
