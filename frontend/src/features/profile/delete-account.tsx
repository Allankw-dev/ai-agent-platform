"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { useDeleteAccount } from "@/lib/api/queries";
import { forgetSession } from "@/lib/supabase";

function sameAddress(typed: string, email: string): boolean {
  return typed.trim().toLowerCase() === email.trim().toLowerCase();
}

/** Deleting your own account, at the foot of the profile page. */
export function DeleteAccount({ email }: { email: string }) {
  const remove = useDeleteAccount();
  const [confirmation, setConfirmation] = useState("");

  return (
    <Card className="border-danger/40">
      <CardHeader>
        <CardTitle>Delete your account</CardTitle>
        <CardDescription>
          Deletes your profile and your sign-in for good. Organizations you belong to keep what was
          made in them, without your name. If you are the only owner of an organization, make
          someone else an owner or delete it first. This cannot be undone.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            remove.mutate(confirmation, {
              onSuccess: async () => {
                await forgetSession();
                // A full load, so nothing of the account stays in this page's memory.
                window.location.replace("/");
              },
            });
          }}
        >
          <ErrorNotice error={remove.error} />
          <Field
            id="confirm-account-delete"
            label={`Type "${email}" to confirm`}
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
            autoComplete="off"
            spellCheck={false}
          />
          <Button
            type="submit"
            variant="outline"
            className="w-fit border-danger/60 text-danger hover:bg-danger/10"
            disabled={!sameAddress(confirmation, email) || remove.isPending || remove.isSuccess}
          >
            {remove.isPending || remove.isSuccess ? "Deleting…" : "Delete my account"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
