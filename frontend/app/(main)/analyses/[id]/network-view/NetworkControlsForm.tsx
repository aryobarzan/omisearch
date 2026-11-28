"use client";

import type { NetworkActionState } from "@/app/lib/actions/analysis";
import {
  validateInteractionsCsv,
  type InteractionsValidation,
} from "@/app/lib/csvValidation";
import { Check, LoaderCircle, Network, Upload, X } from "lucide-react";
import { useRef, useState } from "react";
import {
  CsvDropzoneField,
  type FieldValidation,
} from "../../../CsvDropzoneField";

const THRESHOLD_FIELDS = [
  {
    id: "padj_threshold",
    label: "Max padj (FDR)",
    step: "0.005",
    min: "0",
    max: "1",
  },
  {
    id: "lfc_threshold",
    label: "Min |log2FC|",
    step: "0.1",
    min: "0",
  },
  {
    id: "min_score",
    label: "Min Edge Score (optional)",
    step: "0.05",
    min: "0",
    max: "1",
    placeholder: "e.g. 0.70",
  },
] as const;

type ThresholdKey = (typeof THRESHOLD_FIELDS)[number]["id"];

interface NetworkControlsFormProps {
  analysisId: number;
  hasStoredInteractions: boolean;
  formAction: (payload: FormData) => void;
  isPending: boolean;
  state: NetworkActionState;
  onResetSelection: () => void;
}

export function NetworkControlsForm({
  analysisId,
  hasStoredInteractions,
  formAction,
  isPending,
  state,
  onResetSelection,
}: NetworkControlsFormProps) {
  const [thresholds, setThresholds] = useState<Record<ThresholdKey, string>>({
    padj_threshold: "0.05",
    lfc_threshold: "1.0",
    min_score: "",
  });
  const [interactionsFile, setInteractionsFile] = useState<File | null>(null);
  const [fileCheck, setFileCheck] = useState<InteractionsValidation | null>(
    null,
  );
  const [includeIsolated, setIncludeIsolated] = useState(false);
  const [showReplaceDropzone, setShowReplaceDropzone] = useState(false);
  const [prevState, setPrevState] = useState(state);
  const fileSeq = useRef(0);

  if (state !== prevState) {
    setPrevState(state);
    if (state.status === "success") {
      setInteractionsFile(null);
      setFileCheck(null);
      setShowReplaceDropzone(false);
    }
  }

  async function handleFileChange(file: File | null) {
    setInteractionsFile(file);
    const seq = ++fileSeq.current;
    if (!file) {
      setFileCheck(null);
      return;
    }
    const result = await validateInteractionsCsv(file);
    if (seq === fileSeq.current) {
      setFileCheck(result);
    }
  }

  function handleOpenReplace() {
    setInteractionsFile(null);
    setFileCheck(null);
    setShowReplaceDropzone(true);
  }

  function handleCancelReplace() {
    setShowReplaceDropzone(false);
    setInteractionsFile(null);
    setFileCheck(null);
  }

  function handleSubmit(formData: FormData) {
    onResetSelection();
    if (interactionsFile) {
      formData.set("interactions_file", interactionsFile);
    } else {
      formData.delete("interactions_file");
    }
    formAction(formData);
  }

  const fieldValidation: FieldValidation = fileCheck
    ? fileCheck.ok
      ? {
          ok: true,
          summary: `${fileCheck.edgeCount} ${fileCheck.edgeCount === 1 ? "edge" : "edges"} detected${fileCheck.hasScore ? " (with confidence scores)" : ""}`,
        }
      : { ok: false, error: fileCheck.error }
    : null;

  const isDropzoneVisible = !hasStoredInteractions || showReplaceDropzone;
  const isUpdatingStored = hasStoredInteractions && !interactionsFile;
  const canSubmit =
    !isPending &&
    (fileCheck === null || fileCheck.ok) &&
    (Boolean(interactionsFile) || hasStoredInteractions);

  return (
    <form action={handleSubmit} className="flex flex-col gap-4">
      <input type="hidden" name="analysis_id" value={analysisId} />
      <input
        type="hidden"
        name="has_stored_interactions"
        value={hasStoredInteractions ? "true" : "false"}
      />
      {includeIsolated && (
        <input type="hidden" name="include_isolated" value="on" />
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {THRESHOLD_FIELDS.map((field) => (
          <div key={field.id} className="flex flex-col gap-1.5">
            <label
              htmlFor={field.id}
              className="type-label-sm text-on-surface-variant"
            >
              {field.label}
            </label>
            <input
              id={field.id}
              name={field.id}
              type="number"
              step={field.step}
              min={field.min}
              max={"max" in field ? field.max : undefined}
              value={thresholds[field.id]}
              onChange={(e) =>
                setThresholds((prev) => ({
                  ...prev,
                  [field.id]: e.target.value,
                }))
              }
              placeholder={
                "placeholder" in field ? field.placeholder : undefined
              }
              disabled={isPending}
              className="text-input type-metric-md py-2"
            />
          </div>
        ))}

        <div className="flex items-end">
          <button
            type="button"
            role="switch"
            aria-checked={includeIsolated}
            disabled={isPending}
            onClick={() => setIncludeIsolated((v) => !v)}
            className={
              includeIsolated
                ? "chip chip-selected w-full justify-center py-2.5"
                : "chip w-full justify-center rounded-full py-2.5"
            }
          >
            {includeIsolated && (
              <Check
                aria-hidden="true"
                className="size-3.5 shrink-0"
                strokeWidth={2.5}
              />
            )}
            <span>Include isolated genes</span>
          </button>
        </div>
      </div>

      {isDropzoneVisible && (
        <CsvDropzoneField
          label="Interactions CSV"
          required={!hasStoredInteractions}
          hint={
            <>
              columns <code className="font-mono">gene_a,gene_b[,score]</code>
            </>
          }
          icon={<Network aria-hidden="true" className="size-5" />}
          defaultFileName="interactions.csv"
          placeholder={
            "gene_a,gene_b,score\nTP53,MDM2,0.99\nBRCA1,TP53,0.92..."
          }
          disabled={isPending}
          validation={fieldValidation}
          onFileChange={handleFileChange}
        />
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <div className="flex flex-wrap items-center gap-3">
          {hasStoredInteractions && !showReplaceDropzone && (
            <>
              <button
                type="button"
                disabled={isPending}
                onClick={handleOpenReplace}
                className="outlined-filled-button px-4 py-2"
              >
                <Upload aria-hidden="true" className="size-3.5 shrink-0" />
                <span>Replace interactions CSV</span>
              </button>
              <span className="type-body-sm text-xs text-outline">
                Using stored interactions edge list
              </span>
            </>
          )}

          {hasStoredInteractions && showReplaceDropzone && (
            <button
              type="button"
              disabled={isPending}
              onClick={handleCancelReplace}
              className="type-label-lg inline-flex cursor-pointer items-center gap-1 text-xs font-medium text-on-surface-variant transition-colors hover:text-on-surface"
            >
              <X aria-hidden="true" className="size-3.5" />
              <span>Keep stored interactions CSV</span>
            </button>
          )}
        </div>

        <button
          type="submit"
          disabled={!canSubmit}
          className="filled-button ml-auto px-5 py-2.5 text-xs"
        >
          {isPending ? (
            <LoaderCircle
              aria-hidden="true"
              className="size-3.5 shrink-0 animate-spin"
            />
          ) : (
            <Network aria-hidden="true" className="size-3.5 shrink-0" />
          )}
          <span>
            {isPending
              ? isUpdatingStored
                ? "Updating..."
                : "Building..."
              : isUpdatingStored
                ? "Update Network"
                : "Build Network"}
          </span>
        </button>
      </div>

      {state.status === "error" && (
        <div role="alert" className="alert-error">
          {state.message}
        </div>
      )}
    </form>
  );
}
