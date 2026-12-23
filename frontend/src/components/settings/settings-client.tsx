"use client";

import { signOut } from "next-auth/react";
import { useState } from "react";
import { CheckCircle2, Loader2, ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api";
import type { UserProfile } from "@/types/api";

interface SettingsClientProps {
  accessToken: string;
  initialProfile: UserProfile;
}

export function SettingsClient({ accessToken, initialProfile }: SettingsClientProps) {
  const [fullName, setFullName] = useState(initialProfile.full_name);
  const [piiRedaction, setPiiRedaction] = useState(initialProfile.pii_redaction_default);
  const [emailNotifications, setEmailNotifications] = useState(initialProfile.email_notifications);
  const [reminderDays, setReminderDays] = useState(initialProfile.reminder_days_before);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      await apiFetch<UserProfile>("/api/v1/settings", {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({
          full_name: fullName,
          pii_redaction_default: piiRedaction,
          email_notifications: emailNotifications,
          reminder_days_before: Number(reminderDays),
        }),
      });
      setMessage("Settings saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteAccount = async () => {
    const confirmed = window.confirm(
      "This permanently deletes your account, uploaded contracts, and all derived data. This cannot be undone. Continue?"
    );
    if (!confirmed) return;
    setDeleting(true);
    try {
      await apiFetch("/api/v1/settings/account", {
        method: "DELETE",
        token: accessToken,
      });
      await signOut({ callbackUrl: "/" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete account.");
      setDeleting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-8 sm:px-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="text-sm text-muted-foreground">
          Manage your profile, privacy controls, and notification preferences.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Profile & Privacy</CardTitle>
          <CardDescription>
            Your documents are never used for AI model training.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSave(e)} className="space-y-5">
            <div className="space-y-1.5">
              <label htmlFor="settings-email" className="text-sm font-medium">
                Email
              </label>
              <Input id="settings-email" value={initialProfile.email} disabled />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="settings-name" className="text-sm font-medium">
                Full name
              </label>
              <Input
                id="settings-name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            </div>

            <label className="flex items-start gap-3 rounded-md border p-3 text-sm">
              <input
                type="checkbox"
                checked={piiRedaction}
                onChange={(e) => setPiiRedaction(e.target.checked)}
                className="mt-1 h-4 w-4 accent-primary"
              />
              <span>
                <span className="font-medium">Enable PII redaction by default</span>
                <span className="block text-xs text-muted-foreground">
                  Mask emails, phone numbers, tax IDs, and account numbers before sending text to the LLM.
                </span>
              </span>
            </label>

            <label className="flex items-start gap-3 rounded-md border p-3 text-sm">
              <input
                type="checkbox"
                checked={emailNotifications}
                onChange={(e) => setEmailNotifications(e.target.checked)}
                className="mt-1 h-4 w-4 accent-primary"
              />
              <span>
                <span className="font-medium">Email deadline reminders</span>
                <span className="block text-xs text-muted-foreground">
                  Receive email notifications before upcoming contract notice periods and renewals.
                </span>
              </span>
            </label>

            <div className="space-y-1.5">
              <label htmlFor="reminder-days" className="text-sm font-medium">
                Remind me (days before due date)
              </label>
              <Input
                id="reminder-days"
                type="number"
                min={1}
                max={90}
                value={reminderDays}
                onChange={(e) => setReminderDays(Number(e.target.value))}
                className="w-32"
              />
            </div>

            {message && (
              <div className="flex items-center gap-2 text-xs text-emerald-700 dark:text-emerald-300">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                {message}
              </div>
            )}
            {error && <div className="text-xs text-destructive">{error}</div>}

            <Button type="submit" disabled={saving}>
              {saving && <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />}
              Save preferences
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card className="border-destructive/40">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-destructive">
            <ShieldAlert className="h-5 w-5" aria-hidden="true" />
            Danger Zone
          </CardTitle>
          <CardDescription>
            Permanently delete your account, encrypted storage files, extracted clauses, and chat history.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="destructive" disabled={deleting} onClick={() => void handleDeleteAccount()}>
            {deleting && <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />}
            Delete account & all data
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
