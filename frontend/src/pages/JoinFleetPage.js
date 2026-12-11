import { useState } from "react";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import axios from "axios";
import { toast } from "sonner";
import { useAuth } from "@/contexts/AuthContext";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/PasswordInput";
import { Label } from "@/components/ui/label";
import { Truck, Loader2 } from "lucide-react";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/** Invited (managed) drivers set a password and join their company's fleet. */
export default function JoinFleetPage() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const navigate = useNavigate();
  const { login } = useAuth();
  const [form, setForm] = useState({ email: "", password: "", phone: "" });
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (form.password.length < 8) return toast.error("Password must be at least 8 characters");
    setLoading(true);
    try {
      const { data } = await axios.post(`${API}/fleet/accept-invitation`, { ...form, invitation_token: token });
      await login(form.email, form.password);
      toast.success(data.message);
      navigate("/driver/onboarding");
    } catch (err) {
      const d = err.response?.data?.detail;
      toast.error((typeof d === "string" ? d : d?.message) || "Could not join fleet");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen flex items-center justify-center p-4 bg-gradient-to-br from-violet-50 via-white to-emerald-50">
      <Card className="w-full max-w-sm rounded-md shadow-xl">
        <CardContent className="p-6 space-y-5">
          <div className="text-center space-y-2">
            <div className="w-14 h-14 mx-auto rounded-full bg-gradient-to-br from-violet-500 to-emerald-500 flex items-center justify-center shadow-lg">
              <Truck className="w-7 h-7 text-white" />
            </div>
            <h1 className="font-heading font-bold text-2xl">Join your fleet</h1>
            <p className="text-sm text-muted-foreground">Set a password to start receiving your company’s delivery jobs.</p>
          </div>
          {!token ? (
            <p className="text-sm text-center text-red-600">This invite link is missing its token. Ask your company to resend it.</p>
          ) : (
            <form onSubmit={submit} className="space-y-3">
              <div className="space-y-1.5"><Label>Email you were invited with</Label>
                <Input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} data-testid="join-email" /></div>
              <div className="space-y-1.5"><Label>Create password</Label>
                <PasswordInput required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} data-testid="join-password" /></div>
              <div className="space-y-1.5"><Label>Phone (optional)</Label>
                <Input type="tel" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
              <Button type="submit" className="w-full rounded-sm bg-emerald-600 hover:bg-emerald-700" disabled={loading} data-testid="join-submit">
                {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Join fleet"}
              </Button>
            </form>
          )}
          <p className="text-xs text-center text-muted-foreground">Already joined? <Link to="/login" className="text-primary font-medium">Log in</Link></p>
        </CardContent>
      </Card>
    </main>
  );
}
