"use client";

import { Check, Copy, ShieldCheck } from "lucide-react";
import { useState } from "react";

interface InputChecksumsCardProps {
  expressionSha256: string | null;
  annotationsSha256: string | null;
  interactionsSha256: string | null;
  hasInteractions: boolean;
}

interface ChecksumRow {
  key: string;
  label: string;
  hash: string | null;
  emptyLabel: string;
}

export function InputChecksumsCard({
  expressionSha256,
  annotationsSha256,
  interactionsSha256,
  hasInteractions,
}: InputChecksumsCardProps) {
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const rows: ChecksumRow[] = [
    {
      key: "expression",
      label: "Expression CSV",
      hash: expressionSha256,
      emptyLabel: "Not recorded",
    },
    {
      key: "annotations",
      label: "Annotations CSV",
      hash: annotationsSha256,
      emptyLabel: "Not recorded",
    },
    {
      key: "interactions",
      label: "Interactions CSV",
      hash: interactionsSha256,
      emptyLabel: hasInteractions ? "Not recorded" : "Not uploaded",
    },
  ];

  async function handleCopy(key: string, hash: string) {
    try {
      await navigator.clipboard.writeText(hash);
      setCopiedKey(key);
      window.setTimeout(() => {
        setCopiedKey((current) => (current === key ? null : current));
      }, 1500);
    } catch {}
  }

  return (
    <section
      aria-label="Input file checksums"
      className="flex flex-col gap-3 rounded-2xl border border-ghost-border bg-surface-container-lowest/85 px-5 py-4"
    >
      <div className="flex flex-col gap-1">
        <div className="flex items-center gap-1.5">
          <ShieldCheck
            aria-hidden="true"
            className="size-3.5 shrink-0 text-outline"
          />
          <h2 className="type-label-sm text-on-surface-variant">
            Input Checksums (SHA-256)
          </h2>
        </div>
        <p className="type-body-sm text-xs text-outline">
          Cryptographic fingerprints of your uploaded CSV files, used to verify
          data integrity and confirm exact input reproducibility across runs.
        </p>
      </div>

      <dl className="divide-y divide-ghost-border rounded-xl border border-ghost-border bg-surface-container-low/45">
        {rows.map((row) => {
          const isCopied = copiedKey === row.key;
          return (
            <div
              key={row.key}
              className="flex flex-col gap-1 px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
            >
              <dt className="type-label-lg shrink-0 text-xs text-on-surface-variant">
                {row.label}
              </dt>
              <dd className="flex min-w-0 items-center gap-1.5">
                {row.hash ? (
                  <>
                    <code
                      className="type-metric-sm select-all break-all text-[11px] text-on-surface sm:truncate"
                      title={row.hash}
                    >
                      {row.hash}
                    </code>
                    <button
                      type="button"
                      onClick={() => handleCopy(row.key, row.hash!)}
                      className="icon-button h-7 w-7 shrink-0"
                      aria-label={`Copy ${row.label} SHA-256`}
                      title={isCopied ? "Copied" : "Copy SHA-256"}
                    >
                      {isCopied ? (
                        <Check
                          aria-hidden="true"
                          className="size-3.5 text-status-success"
                        />
                      ) : (
                        <Copy aria-hidden="true" className="size-3.5" />
                      )}
                    </button>
                  </>
                ) : (
                  <span className="type-body-sm text-xs italic text-outline">
                    {row.emptyLabel}
                  </span>
                )}
              </dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}
