import { readCsvTable } from "./csv";

const SUSPICIOUS_ID_PATTERNS: readonly RegExp[] = [
  /[^\s@]+@[^\s@]+\.[^\s@]+/, // email address
  /(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)/, // SSN-like pattern
  /(?<!\d)(?:19|20)\d{2}[-/]\d{2}[-/]\d{2}(?!\d)/, // ISO date (e.g. DOB)
  /(?<!\d)\d{2}\/\d{2}\/(?:19|20)\d{2}(?!\d)/, // US date (e.g. DOB)
  /(?<![a-z0-9])mrn[-_:\s]?\d{4,}(?!\d)/i, // Medical Record Number prefix
];

export interface SampleIdMappingEntry {
  original: string;
  pseudonym: string;
}

export interface PseudonymizedUploadResult {
  expressionFile: File;
  annotationsFile: File;
  mapping: SampleIdMappingEntry[];
  droppedColumns: string[];
}

function escapeCsvCell(value: string): string {
  if (/[",\n\r]/.test(value)) {
    return `"${value.replace(/"/g, '""')}"`;
  }
  return value;
}

function formatCsvRows(rows: string[][]): string {
  return `${rows.map((r) => r.map(escapeCsvCell).join(",")).join("\n")}\n`;
}

/** Return any annotation column headers beyond `sample` and `group`. */
export function detectExtraAnnotationColumns(header: string[]): string[] {
  return header.filter((col) => col !== "sample" && col !== "group");
}

/** Return unique sample IDs matching direct-identifier patterns (email, SSN, DOB, MRN). */
export function detectSuspiciousSampleIds(sampleIds: string[]): string[] {
  const flagged: string[] = [];
  const seen = new Set<string>();
  for (const raw of sampleIds) {
    const val = raw.trim();
    if (!val || seen.has(val)) continue;
    if (SUSPICIOUS_ID_PATTERNS.some((pat) => pat.test(val))) {
      flagged.push(val);
      seen.add(val);
    }
  }
  return flagged;
}

/**
 * Rewrite sample IDs consistently across expression and annotations CSVs in browser memory
 * (e.g. `PT_Smith_01` -> `SAMP_001`) and strip any extra annotation columns before upload.
 */
export async function pseudonymizeUploadFiles(
  exprFile: File,
  annFile: File,
): Promise<PseudonymizedUploadResult> {
  const [exprTable, annTable] = await Promise.all([
    readCsvTable(exprFile, {
      label: "Expression",
      emptyRowsNoun: "gene",
      minColumns: {
        count: 2,
        error:
          "Expression CSV must have a gene identifier column and at least one sample column.",
      },
    }),
    readCsvTable(annFile, {
      label: "Annotations",
      emptyRowsNoun: "sample",
      requiredColumns: ["sample", "group"] as const,
    }),
  ]);

  if (!exprTable.ok) throw new Error(exprTable.error);
  if (!annTable.ok) throw new Error(annTable.error);

  const { sample: sampleIdx, group: groupIdx } = annTable.columns;
  const droppedColumns = detectExtraAnnotationColumns(annTable.header);

  // Collect all unique sample IDs (annotated samples first, then any extra expression columns).
  const orderedSamples: string[] = [];
  const seenSamples = new Set<string>();
  for (const row of annTable.rows) {
    const sample = row.cells[sampleIdx] ?? "";
    if (sample && !seenSamples.has(sample)) {
      seenSamples.add(sample);
      orderedSamples.push(sample);
    }
  }
  for (const col of exprTable.header.slice(1)) {
    if (col && !seenSamples.has(col)) {
      seenSamples.add(col);
      orderedSamples.push(col);
    }
  }

  const padWidth = Math.max(3, String(orderedSamples.length).length);
  const idMap = new Map<string, string>();
  const mapping: SampleIdMappingEntry[] = orderedSamples.map(
    (original, index) => {
      const pseudonym = `SAMP_${String(index + 1).padStart(padWidth, "0")}`;
      idMap.set(original, pseudonym);
      return { original, pseudonym };
    },
  );

  // Rewrite expression header sample columns; keep gene IDs and numeric matrix values verbatim.
  const newExprHeader = [
    exprTable.header[0],
    ...exprTable.header.slice(1).map((col) => idMap.get(col) ?? col),
  ];
  const newExprRows = [
    newExprHeader,
    ...exprTable.rows.map((r) => r.cells.slice(0, exprTable.header.length)),
  ];
  const newExprCsv = formatCsvRows(newExprRows);

  // Rewrite annotations to strictly `sample,group` with pseudonymized sample IDs.
  const newAnnRows: string[][] = [
    ["sample", "group"],
    ...annTable.rows.map((r) => {
      const orig = r.cells[sampleIdx] ?? "";
      const group = r.cells[groupIdx] ?? "";
      return [idMap.get(orig) ?? orig, group];
    }),
  ];
  const newAnnCsv = formatCsvRows(newAnnRows);

  return {
    expressionFile: new File([newExprCsv], exprFile.name, { type: "text/csv" }),
    annotationsFile: new File([newAnnCsv], annFile.name, { type: "text/csv" }),
    mapping,
    droppedColumns,
  };
}

/** Download the local-only original <-> pseudonym mapping CSV directly in the browser. */
export function downloadPseudonymMappingCsv(
  mapping: SampleIdMappingEntry[],
  runName: string,
): void {
  const rows: string[][] = [
    ["original_sample", "pseudonym"],
    ...mapping.map((m) => [m.original, m.pseudonym]),
  ];
  const blob = new Blob([formatCsvRows(rows)], {
    type: "text/csv;charset=utf-8;",
  });
  const url = URL.createObjectURL(blob);
  const slug =
    runName
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_|_$/g, "") || "omisearch";
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug}_sample_id_mapping.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
