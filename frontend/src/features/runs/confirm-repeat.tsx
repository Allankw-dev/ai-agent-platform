import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

/** Shown before a run that already did something outside is run again. */
export function ConfirmRepeat({
  action,
  pending,
  onConfirm,
  onCancel,
}: {
  action: string;
  pending: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <Alert variant="info">
      <div className="space-y-3">
        <p>
          This run already carried out an action that someone approved. Running it again could do it
          a second time. The agent will ask for approval again first.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" disabled={pending} onClick={onConfirm}>
            {pending ? "Starting…" : action}
          </Button>
          <Button size="sm" variant="ghost" disabled={pending} onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </div>
    </Alert>
  );
}
