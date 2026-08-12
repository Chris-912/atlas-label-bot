export interface ActionObservation {
  verb: string;
  object: string;
  hand: "left" | "right" | "both" | "unknown";
  descriptor?: string | null;
  evidence?: string | null;
  order?: number | null;
}

export interface ObservationsResult {
  actions: ActionObservation[];
  summary?: string | null;
  confidence?: number | null;
}

export interface Violation {
  type: string;
  message: string;
}

export interface CriticResult {
  result: "PASS" | "FAIL" | "UNCERTAIN";
  violations: Violation[];
  confidence: number;
  summary: string;
}

export interface ValidationSummary {
  deterministic: { passed: boolean; errors: Violation[] };
  critic: CriticResult | null;
  overall_passed: boolean;
  confidence: number;
  recommendation: "ready" | "review" | "stop";
}

export interface SegmentDetail {
  id: number;
  segment_identifier?: string | null;
  video_path: string;
  original_filename?: string | null;
  original_atlas_label?: string | null;
  ai_label?: string | null;
  final_label?: string | null;
  confidence?: number | null;
  status: string;
  observations?: ObservationsResult | null;
  validation?: ValidationSummary | null;
  created_at: string;
  updated_at: string;
}

export interface PipelineResult {
  segment_id: number;
  observations: ObservationsResult;
  draft_label: string;
  final_label: string;
  validation: ValidationSummary;
  confidence: number;
  recommendation: string;
  pipeline_version?: string;
  vision_api_calls?: number;
  ai_correction_calls?: number;
}

const API = "/api";

async function readError(res: Response): Promise<string> {
  const text = await res.text();
  try {
    const data = JSON.parse(text) as { detail?: string | { msg?: string }[] };
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) {
      return data.detail.map((d) => d.msg ?? JSON.stringify(d)).join("; ");
    }
  } catch {
    // not JSON
  }
  return text || res.statusText;
}

export async function uploadSegment(file: File): Promise<{ id: number }> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API}/segments`, { method: "POST", body: form });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function analyzeSegment(id: number): Promise<PipelineResult> {
  const res = await fetch(`${API}/segments/${id}/analyze`, { method: "POST" });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function getSegment(id: number): Promise<SegmentDetail> {
  const res = await fetch(`${API}/segments/${id}`);
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function saveReview(payload: {
  segment_id: number;
  human_label: string;
  review_result: "accepted" | "corrected" | "rejected";
  reviewer_note?: string;
}) {
  const res = await fetch(`${API}/reviews`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export function videoUrl(segmentId: number, filename: string) {
  return `/media/${segmentId}/${encodeURIComponent(filename || "segment.mp4")}`;
}

export interface LabelBlockResult {
  index: number;
  timestamp_line?: string | null;
  original_label: string;
  corrected_label: string;
  changed: boolean;
  changes: string[];
  validation: { passed: boolean; errors: Violation[] };
}

export interface PasteCorrectResult {
  original_text: string;
  corrected_text: string;
  blocks: LabelBlockResult[];
  validation: ValidationSummary;
}

export async function correctPastedLabels(text: string): Promise<PasteCorrectResult> {
  const res = await fetch(`${API}/labels/correct`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export interface SegmentCorrectionResult {
  number: number;
  start: string;
  end: string;
  duration: string;
  candidate_label: string;
  corrected_label: string;
  confidence: number;
  changed: boolean;
  source: "vision" | "local";
  validation: ValidationSummary;
}

export interface BatchCorrectResult {
  original_text: string;
  corrected_text: string;
  segments: SegmentCorrectionResult[];
  vision_api_calls: number;
  output_format: string;
}

export async function batchCorrectSegments(payload: {
  text: string;
  file?: File | null;
  segmentId?: number | null;
  outputFormat?: "auto" | "compact" | "atlas_ui";
}): Promise<BatchCorrectResult> {
  const form = new FormData();
  form.append("text", payload.text);
  form.append("output_format", payload.outputFormat ?? "auto");
  if (payload.file) form.append("file", payload.file);
  if (payload.segmentId != null) form.append("segment_id", String(payload.segmentId));

  const res = await fetch(`${API}/batch/correct`, { method: "POST", body: form });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}
