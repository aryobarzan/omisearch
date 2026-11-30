"use client";

import { deleteAnalysisRun } from "@/app/lib/actions/analysis";
import type { AuditEvent } from "@/app/lib/types/analysis";
import { ChevronDown, History, LoaderCircle, Trash2 } from "lucide-react";
import {
  useEffect,
  useEffectEvent,
  useId,
  useRef,
  useState,
  useTransition,
} from "react";

interface AuditTrailCardProps {
  analysisId: number;
  events: AuditEvent[];
}

const ACTION_LABELS: Record<string, string> = {
  "analysis.upload": "Dataset ingested",
  "analysis.run": "DGE analysis executed",
  "analysis.network_build": "Interaction network built",
  "analysis.manifest_export": "Provenance manifest exported",
  "analysis.delete": "Analysis deleted",
};

function formatUtcTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function summarizeDetails(event: AuditEvent): string[] {
  const d = event.details;
  const parts: string[] = [];

  if (typeof d.source === "string") {
    parts.push(`source: ${d.source}`);
  }
  if (typeof d.dropped_pii_columns === "number" && d.dropped_pii_columns > 0) {
    parts.push(`${d.dropped_pii_columns} extra column(s) stripped`);
  }
  if (typeof d.test_method === "string") {
    parts.push(`test: ${d.test_method}`);
  }
  if (
    typeof d.significant_genes === "number" &&
    typeof d.total_genes === "number"
  ) {
    parts.push(`${d.significant_genes}/${d.total_genes} significant`);
  }
  if (typeof d.node_count === "number" && typeof d.edge_count === "number") {
    parts.push(`${d.node_count} nodes, ${d.edge_count} edges`);
  }
  if (typeof d.results_sha256 === "string") {
    parts.push(`results: ${d.results_sha256.slice(0, 12)}…`);
  }

  return parts;
}

export function AuditTrailCard({ analysisId, events }: AuditTrailCardProps) {
  const [open, setOpen] = useState(false);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [isDeleting, startDeleteTransition] = useTransition();

  const dialogTitleId = useId();
  const cancelButtonRef = useRef<HTMLButtonElement>(null);

  const onEscape = useEffectEvent(() => {
    if (!isDeleting) {
      setDialogOpen(false);
    }
  });

  useEffect(() => {
    if (!dialogOpen) return;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    cancelButtonRef.current?.focus();

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onEscape();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = prevOverflow;
      previouslyFocused?.focus();
    };
  }, [dialogOpen]);

  function handleConfirmDelete() {
    setDeleteError(null);
    startDeleteTransition(async () => {
      const result = await deleteAnalysisRun(analysisId);
      if (result?.status === "error") {
        setDeleteError(result.message);
        setDialogOpen(false);
      }
    });
  }

  return (
    <section
      aria-label="Run audit trail and data lifecycle"
      className="flex flex-col gap-3 rounded-t-md rounded-b-2xl border border-ghost-border bg-surface-container-lowest/85 px-5 py-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          aria-expanded={open}
          className="inline-flex cursor-pointer items-center gap-2 text-left transition-opacity hover:opacity-80"
        >
          <History
            aria-hidden="true"
            className="size-3.5 shrink-0 text-outline"
          />
          <span className="type-label-sm text-on-surface-variant">
            Audit Trail ({events.length}{" "}
            {events.length === 1 ? "event" : "events"})
          </span>
          <ChevronDown
            aria-hidden="true"
            className={`size-4 text-outline transition-transform ${open ? "rotate-180" : ""}`}
          />
        </button>

        <button
          type="button"
          onClick={() => setDialogOpen(true)}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-error/25 bg-error/5 px-3 py-1.5 text-xs font-semibold text-error transition-colors hover:bg-error/10 active:bg-error/15"
        >
          <Trash2 aria-hidden="true" className="size-3.5 shrink-0" />
          <span>Delete Run</span>
        </button>
      </div>

      {deleteError && (
        <p role="alert" className="type-body-sm text-xs text-error">
          {deleteError}
        </p>
      )}

      {dialogOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby={dialogTitleId}
          className="fixed inset-0 z-50 flex items-center justify-center bg-on-surface/40 p-4 backdrop-blur-sm"
          onClick={(e) => {
            if (e.target === e.currentTarget && !isDeleting) {
              setDialogOpen(false);
            }
          }}
        >
          <div className="flex w-full max-w-md flex-col gap-5 rounded-3xl border border-ghost-border-strong bg-surface-container-lowest p-6 shadow-2xl md:p-7">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-error/12 text-error">
                <Trash2 aria-hidden="true" className="size-5" />
              </div>
              <h3
                id={dialogTitleId}
                className="type-headline-sm text-lg font-semibold text-on-surface"
              >
                Delete Analysis Run?
              </h3>
            </div>

            <div className="type-body-md rounded-2xl border border-ghost-border bg-surface-container-low/60 p-4 leading-relaxed text-on-surface-variant">
              This will permanently erase the uploaded CSV inputs, DGE results,
              and stored interaction network for{" "}
              <strong className="font-semibold text-on-surface">
                Run #{analysisId}
              </strong>
              . An append-only deletion entry will be retained in the audit log.
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <button
                ref={cancelButtonRef}
                type="button"
                onClick={() => setDialogOpen(false)}
                disabled={isDeleting}
                className="nav-pill-button px-4 py-2 text-sm disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                disabled={isDeleting}
                className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-full bg-error px-5 py-2.5 text-sm font-semibold text-on-error shadow-xs transition-opacity hover:opacity-90 active:opacity-80 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isDeleting ? (
                  <LoaderCircle
                    aria-hidden="true"
                    className="size-4 animate-spin"
                  />
                ) : (
                  <Trash2 aria-hidden="true" className="size-4 shrink-0" />
                )}
                <span>{isDeleting ? "Deleting..." : "Confirm Delete"}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {open && (
        <div className="flex flex-col gap-2">
          <p className="type-body-sm text-xs text-outline">
            Append-only log of lifecycle events recorded for this run (client
            IPs are stored as truncated SHA-256 hashes; deletion events are
            retained after erasure).
          </p>

          {events.length === 0 ? (
            <p className="type-body-sm text-xs italic text-outline">
              No audit events recorded for this run.
            </p>
          ) : (
            <ol className="divide-y divide-ghost-border rounded-xl border border-ghost-border bg-surface-container-low/45">
              {events.map((event) => {
                const summary = summarizeDetails(event);
                return (
                  <li
                    key={event.id}
                    className="flex flex-col gap-1 px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                  >
                    <div className="flex flex-col gap-0.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="type-label-lg text-xs font-semibold text-on-surface">
                          {ACTION_LABELS[event.action] ?? event.action}
                        </span>
                        <code className="type-metric-sm rounded bg-surface-container px-1.5 py-0.5 text-[10px] text-on-surface-variant">
                          {event.action}
                        </code>
                      </div>
                      {summary.length > 0 && (
                        <span className="type-body-sm text-xs text-outline">
                          {summary.join(" · ")}
                        </span>
                      )}
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-2 text-[11px] text-outline">
                      {event.client_ip_hash && (
                        <code
                          className="type-metric-sm text-[10px] text-outline"
                          title="Truncated SHA-256 hash of client IP"
                        >
                          ip:{event.client_ip_hash.slice(0, 8)}
                        </code>
                      )}
                      <span className="type-metric-sm">
                        {formatUtcTimestamp(event.created_at)}
                      </span>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      )}
    </section>
  );
}
