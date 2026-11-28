"use client";

import { use, useCallback, useEffect, useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { merchantFetch, type TeamOverview } from "@/features/merchant/api";

export default function TeamPage({ params }: { params: Promise<{ businessId: string }> }) {
  const { businessId } = use(params);
  const [team, setTeam] = useState<TeamOverview | null>(null);
  const [phone, setPhone] = useState("+91");
  const [role, setRole] = useState<"staff" | "manager">("staff");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setTeam(await merchantFetch<TeamOverview>(`/businesses/${businessId}/team`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load team.");
    }
  }, [businessId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleInvite(e: FormEvent) {
    e.preventDefault();
    setMsg(null);
    setError(null);
    try {
      await merchantFetch(`/businesses/${businessId}/team/invitations`, {
        method: "POST",
        body: JSON.stringify({ invited_phone_e164: phone, role }),
      });
      setMsg("Invitation created.");
      setPhone("+91");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send invitation.");
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold tracking-tight">Team & Staff Invitations</h1>

      <Card className="p-5">
        <form onSubmit={(e) => void handleInvite(e)} className="flex flex-col gap-3 sm:flex-row">
          <Input
            required
            placeholder="Staff mobile (+91...)"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            className="flex-1"
          />
          <select
            aria-label="Role"
            value={role}
            onChange={(e) => setRole(e.target.value as "staff" | "manager")}
            className="min-h-11 rounded-lg border border-border bg-background px-3 text-sm"
          >
            <option value="staff">Staff (view dashboard)</option>
            <option value="manager">Manager (edit profile & items)</option>
          </select>
          <Button type="submit">Invite</Button>
        </form>
        {msg ? <p className="mt-2 text-xs text-emerald-700">{msg}</p> : null}
        {error ? <p className="mt-2 text-xs text-rose-600">{error}</p> : null}
      </Card>

      {team ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="divide-y divide-border p-5">
            <h2 className="pb-3 text-sm font-semibold">Active Members</h2>
            {team.members.map((m) => (
              <div key={m.membership_id} className="flex items-center justify-between py-3 text-sm">
                <div>
                  <p className="font-medium">{m.full_name || m.phone_e164}</p>
                  <p className="text-xs text-muted-foreground">{m.phone_e164}</p>
                </div>
                <Badge variant="verified">{m.role}</Badge>
              </div>
            ))}
          </Card>

          <Card className="divide-y divide-border p-5">
            <h2 className="pb-3 text-sm font-semibold">Pending Invitations</h2>
            {team.invitations.length === 0 ? (
              <p className="pt-3 text-sm text-muted-foreground">No invitations sent yet.</p>
            ) : (
              team.invitations.map((inv) => (
                <div key={inv.id} className="flex items-center justify-between py-3 text-sm">
                  <span>{inv.invited_phone_e164 || inv.invited_email}</span>
                  <Badge variant="demo">
                    {inv.role} · {inv.status}
                  </Badge>
                </div>
              ))
            )}
          </Card>
        </div>
      ) : null}
    </div>
  );
}
