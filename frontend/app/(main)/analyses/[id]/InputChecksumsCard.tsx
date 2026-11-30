"use client";

import { fetchAnalysisManifest } from "@/app/lib/actions/analysis";
import { Check, Copy, Download, ShieldCheck } from "lucide-react";
import { useState } from "react";

interface InputChecksumsCardProps {
  analysisId: number;
  runName: string;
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

function downloadManifestJson(
  manifest: Record<string, unknown>,
  runName: string,
  analysisId: number,
): void {
  const blob = new Blob([`${JSON.stringify(manifest, null, 2)}\n`], {
    type: "application/json;charset=utf-8;",
  });
  const url = URL.createObjectURL(blob);
  const slug =
    runName
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_|_$/g, "") || `run_${analysisId}`;
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug}_manifest.json`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function InputChecksumsCard({
  analysisId,
  runName,
  expressionSha256,
  annotationsSha256,
  interactionsSha256,
  hasInteractions,
}: InputChecksumsCardProps) {
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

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

  async function handleDownloadManifest() {
    setExporting(true);
    setExportError(null);
    try {
      const result = await fetchAnalysisManifest(analysisId);
      if (result.status === "error") {
        setExportError(result.message);
        return;
      }
      downloadManifestJson(result.manifest, runName, analysisId);
    } catch {
      setExportError("Could not download provenance manifest.");
    } finally {
      setExporting(false);
    }
  }

  return (
    <section
      aria-label="Data provenance and input checksums"
      className="flex flex-col gap-3 rounded-t-2xl rounded-b-md border border-ghost-border bg-surface-container-lowest/85 px-5 py-4"
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-1.5">
            <ShieldCheck
              aria-hidden="true"
              className="size-3.5 shrink-0 text-outline"
            />
            <h2 className="type-label-sm text-on-surface-variant">
              Provenance &amp; Input Checksums (SHA-256)
            </h2>
          </div>
          <p className="type-body-sm text-xs text-outline">
            Cryptographic fingerprints of your uploaded CSV files and full run
            provenance record (parameters, output digest, and runtime library
            versions) for reproducibility.
          </p>
        </div>

        <button
          type="button"
          onClick={handleDownloadManifest}
          disabled={exporting}
          className="outlined-filled-button shrink-0 self-start px-3.5 py-2 text-xs"
        >
          <Download aria-hidden="true" className="size-3.5 shrink-0" />
          <span>
            {exporting ? "Exporting..." : "Download Provenance Manifest"}
          </span>
        </button>
      </div>

      {exportError && (
        <p role="alert" className="type-body-sm text-xs text-error">
          {exportError}
        </p>
      )}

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
