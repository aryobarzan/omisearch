"use client";

import {
  loadAndRunSampleAnalysis,
  type UploadActionState,
} from "@/app/lib/actions/analysis";
import {
  ArrowRight,
  BookOpen,
  Check,
  ExternalLink,
  LoaderCircle,
  Play,
} from "lucide-react";
import Link from "next/link";
import { useActionState, useId, useState } from "react";

const INITIAL_STATE: UploadActionState = { status: "idle" };

const TEST_OPTIONS = [
  { value: "welch_t", label: "Welch’s t-test (default)" },
  { value: "mann_whitney", label: "Mann–Whitney U" },
] as const;

type TestMethod = (typeof TEST_OPTIONS)[number]["value"];

export default function SampleDatasetCard() {
  const [state, formAction, isPending] = useActionState(
    loadAndRunSampleAnalysis,
    INITIAL_STATE,
  );
  const [testMethod, setTestMethod] = useState<TestMethod>("welch_t");
  const testGroupLabelId = useId();

  const selectedLabel =
    TEST_OPTIONS.find((opt) => opt.value === testMethod)?.label ??
    "Welch’s t-test";

  return (
    <section className="relative overflow-hidden rounded-3xl bg-primary p-6 text-on-primary shadow-primary md:p-8">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-20 -bottom-20 h-80 w-80 rounded-full bg-on-primary/5 blur-3xl"
      />

      <form action={formAction} className="relative flex flex-col gap-6">
        <input type="hidden" name="test_method" value={testMethod} />

        <div className="flex flex-col gap-5">
          <div className="flex flex-col gap-1.5">
            <h2 className="type-headline-md text-2xl font-semibold tracking-tight text-on-primary">
              Quick-Start Sample Dataset
            </h2>
            <p className="type-body-md leading-relaxed text-on-primary-container/90 md:text-base">
              200 genes × 12 samples (6{" "}
              <code className="font-mono text-[0.9em]">control</code> vs. 6{" "}
              <code className="font-mono text-[0.9em]">treated</code>, log2
              scale) with both up- and down-regulated Hallmark modules.
            </p>
          </div>

          <div className="flex flex-col gap-2.5 pt-1">
            <span
              id={testGroupLabelId}
              className="type-label-lg font-semibold text-primary-fixed/90"
            >
              Statistical Test
            </span>
            <div
              role="radiogroup"
              aria-labelledby={testGroupLabelId}
              className="chip-group self-start"
            >
              {TEST_OPTIONS.map((option) => {
                const selected = testMethod === option.value;

                return (
                  <button
                    key={option.value}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    disabled={isPending}
                    onClick={() => setTestMethod(option.value)}
                    className={
                      selected
                        ? "chip chip-inverted chip-selected"
                        : "chip chip-inverted"
                    }
                  >
                    {selected && (
                      <Check
                        aria-hidden="true"
                        className="size-4 shrink-0 text-primary"
                        strokeWidth={2.5}
                      />
                    )}
                    <span>{option.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <p className="type-body-sm flex items-start gap-2 text-xs text-on-primary-container/80">
          <BookOpen
            aria-hidden="true"
            className="mt-0.5 size-3.5 shrink-0 text-primary-fixed/90"
          />
          <span>
            Gene symbols are drawn from the{" "}
            <a
              href="https://www.gsea-msigdb.org/gsea/msigdb/human/collections.jsp#H"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 font-medium text-on-primary underline decoration-on-primary/40 underline-offset-2 transition-colors hover:decoration-on-primary"
            >
              <span>MSigDB Human Hallmark Gene Sets</span>
              <ExternalLink aria-hidden="true" className="size-3 shrink-0" />
            </a>{" "}
            (v2026.2.Hs, Ensembl 116;{" "}
            <a
              href="https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4707969/"
              target="_blank"
              rel="noopener noreferrer"
              className="underline decoration-on-primary/40 underline-offset-2 transition-colors hover:text-on-primary hover:decoration-on-primary"
            >
              Liberzon et al., <em>Cell Syst.</em> 2015
            </a>
            ).
          </span>
        </p>

        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div className="min-h-5">
            {isPending && (
              <p
                role="status"
                className="type-body-sm font-medium text-on-primary-container/90"
              >
                Analyzing sample dataset with {selectedLabel}...
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={isPending}
            className="filled-button filled-button-inverted ml-auto w-full px-7 py-3 text-sm shadow-lg sm:w-auto"
          >
            {isPending ? (
              <LoaderCircle
                aria-hidden="true"
                className="size-4 shrink-0 animate-spin"
              />
            ) : (
              <Play
                aria-hidden="true"
                className="size-4 shrink-0 fill-current"
              />
            )}
            <span>{isPending ? "Running analysis..." : "Analyze"}</span>
          </button>
        </div>
      </form>

      {state.status === "error" && (
        <div role="alert" className="alert-error relative mt-4 text-sm">
          {state.message}
        </div>
      )}

      {state.status === "success" && (
        <div
          role="status"
          className="relative mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-on-primary/20 bg-on-primary/12 px-4 py-3 text-sm text-on-primary"
        >
          <span>
            <strong className="font-semibold">{state.run.name}</strong>{" "}
            completed:{" "}
            <strong className="type-metric-md font-semibold">
              {state.run.significant_genes} / {state.run.total_genes}
            </strong>{" "}
            significant genes (
            <code className="font-mono text-xs">padj ≤ 0.05</code>,{" "}
            {state.run.group_a} vs. {state.run.group_b}).
          </span>
          <Link
            href={`/analyses/${state.run.id}`}
            className="filled-button filled-button-inverted gap-1.5 px-3.5 py-1.5 text-xs"
          >
            <span>View results</span>
            <ArrowRight aria-hidden="true" className="size-3.5" />
          </Link>
        </div>
      )}
    </section>
  );
}
