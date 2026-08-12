import { useCallback, useState } from "react";
import {
  analyzeSegment,
  batchCorrectSegments,
  BatchCorrectResult,
  correctPastedLabels,
  getSegment,
  PasteCorrectResult,
  saveReview,
  SegmentDetail,
  uploadSegment,
  videoUrl,
  PipelineResult,
} from "./api/client";

export default function App() {
  const [segment, setSegment] = useState<SegmentDetail | null>(null);
  const [pipeline, setPipeline] = useState<PipelineResult | null>(null);
  const [editLabel, setEditLabel] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [pasteInput, setPasteInput] = useState("");
  const [pasteResult, setPasteResult] = useState<PasteCorrectResult | null>(null);
  const [batchVideoFile, setBatchVideoFile] = useState<File | null>(null);
  const [batchResult, setBatchResult] = useState<BatchCorrectResult | null>(null);

  const refreshSegment = useCallback(async (id: number) => {
    const detail = await getSegment(id);
    setSegment(detail);
    setEditLabel(detail.final_label || detail.ai_label || "");
  }, []);

  const handleUpload = async (file: File) => {
    setLoading(true);
    setError(null);
    try {
      const created = await uploadSegment(file);
      await refreshSegment(created.id);
      setPipeline(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setLoading(false);
    }
  };

  const handleAnalyze = async () => {
    if (!segment) return;
    setLoading(true);
    setError(null);
    try {
      const result = await analyzeSegment(segment.id);
      setPipeline(result);
      setEditLabel(result.final_label);
      await refreshSegment(segment.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = async () => {
    await navigator.clipboard.writeText(editLabel);
  };

  const handlePasteCorrect = async () => {
    if (!pasteInput.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const result = await correctPastedLabels(pasteInput);
      setPasteResult(result);
      setBatchResult(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Label correction failed");
    } finally {
      setLoading(false);
    }
  };

  const handleCopyCorrected = async () => {
    const text = batchResult?.corrected_text || pasteResult?.corrected_text;
    if (text) await navigator.clipboard.writeText(text);
  };

  const handleBatchCorrect = async () => {
    if (!pasteInput.trim()) return;
    if (!batchVideoFile && !segment) {
      setError("Upload a video file or upload a segment below first.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const result = await batchCorrectSegments({
        text: pasteInput,
        file: batchVideoFile,
        segmentId: segment?.id ?? null,
        outputFormat: "auto",
      });
      setBatchResult(result);
      setPasteResult(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Batch correction failed");
    } finally {
      setLoading(false);
    }
  };

  const handleSaveReview = async () => {
    if (!segment) return;
    setLoading(true);
    setError(null);
    try {
      await saveReview({
        segment_id: segment.id,
        human_label: editLabel,
        review_result: "corrected",
        reviewer_note: note || undefined,
      });
      await refreshSegment(segment.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setLoading(false);
    }
  };

  const validation = pipeline?.validation || segment?.validation;
  const observations = pipeline?.observations || segment?.observations;

  return (
    <div className="app">
      <header>
        <h1>Atlas Label Bot</h1>
        <p>Batch segment correction — verify labels against video, preserve timestamps, output Atlas format.</p>
      </header>

      {error && <div className="error">{error}</div>}

      <section className="panel">
        <h2>Paste all segments</h2>
        <p style={{ margin: "0 0 0.75rem", color: "#5a6278", fontSize: "0.95rem" }}>
          Paste your full Atlas segment list. Output format and durations are taken from your paste — each segment keeps its own timestamps and computed span.
        </p>
        <textarea
          placeholder={`1\n0:00.0\n→\n0:04.9\n(4.9s)\n19w\n⚠ 35%\nplace blister in packet with left hand, hold scissors with right hand`}
          value={pasteInput}
          onChange={(e) => setPasteInput(e.target.value)}
          style={{ minHeight: "220px" }}
          disabled={loading}
        />
        <div className="actions-row">
          <label className="secondary" style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem", padding: "0.55rem 1rem", borderRadius: 8, cursor: "pointer" }}>
            Video for batch
            <input
              type="file"
              accept="video/*"
              disabled={loading}
              style={{ maxWidth: "220px" }}
              onChange={(e) => setBatchVideoFile(e.target.files?.[0] ?? null)}
            />
          </label>
        </div>
        <div className="actions-row">
          <button onClick={() => void handlePasteCorrect()} disabled={loading || !pasteInput.trim()}>
            {loading ? "Working…" : "Correct labels (text only)"}
          </button>
          <button onClick={() => void handleBatchCorrect()} disabled={loading || !pasteInput.trim()}>
            {loading ? "Analyzing video…" : "Correct with video"}
          </button>
          {(pasteResult || batchResult) && (
            <button className="secondary" onClick={() => void handleCopyCorrected()}>
              Copy corrected
            </button>
          )}
        </div>
        {(batchResult || pasteResult) && (
          <>
            {pasteResult && !batchResult && pasteResult.blocks.map((block) => (
              <div key={block.index} style={{ marginTop: "0.75rem", fontSize: "0.9rem" }}>
                {block.timestamp_line && (
                  <div style={{ color: "#5a6278" }}>{block.timestamp_line}</div>
                )}
                <div>
                  {block.changed ? (
                    <>
                      <span style={{ textDecoration: "line-through", color: "#868e96" }}>{block.original_label}</span>
                      {" → "}
                      <strong>{block.corrected_label}</strong>
                    </>
                  ) : (
                    <strong>{block.corrected_label || block.original_label}</strong>
                  )}
                </div>
                {!block.validation.passed &&
                  block.validation.errors.map((e, i) => (
                    <div key={i} style={{ color: "#c92a2a" }}>
                      {e.type}: {e.message}
                    </div>
                  ))}
              </div>
            ))}
            {batchResult?.segments.map((seg) => (
              <div key={seg.number} style={{ marginTop: "0.75rem", fontSize: "0.9rem" }}>
                <div style={{ color: "#5a6278" }}>
                  #{seg.number} {seg.start}→{seg.end}{seg.duration} · CONFIDENCE:{" "}
                  {(seg.confidence * 100).toFixed(0)}%
                </div>
                <div>
                  {seg.changed ? (
                    <>
                      <span style={{ textDecoration: "line-through", color: "#868e96" }}>{seg.candidate_label}</span>
                      {" → "}
                      <strong>{seg.corrected_label}</strong>
                    </>
                  ) : (
                    <strong>{seg.corrected_label}</strong>
                  )}
                </div>
                {!seg.validation.deterministic.passed &&
                  seg.validation.deterministic.errors.map((e, i) => (
                    <div key={`d-${i}`} style={{ color: "#c92a2a" }}>
                      {e.type}: {e.message}
                    </div>
                  ))}
              </div>
            ))}
            <p style={{ marginTop: "1rem", color: "#5a6278", fontSize: "0.9rem" }}>
              Full copy block (timestamps preserved):
            </p>
            <textarea
              readOnly
              value={batchResult?.corrected_text ?? pasteResult?.corrected_text ?? ""}
              style={{ marginTop: "0.5rem", minHeight: "220px", background: "#f8faff", fontFamily: "monospace" }}
            />
            {batchResult && (
              <p style={{ color: "#5a6278", fontSize: "0.9rem" }}>
                {batchResult.segments.length} segments · {batchResult.vision_api_calls} vision call(s) · output:{" "}
                {batchResult.output_format === "atlas_ui"
                  ? "Atlas UI"
                  : batchResult.output_format === "final_verified"
                    ? "Final verified"
                    : "compact"}
              </p>
            )}
          </>
        )}
      </section>

      <section className="panel">
        <h2>Upload segment</h2>
        <input
          type="file"
          accept="video/*"
          disabled={loading}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void handleUpload(file);
          }}
        />
        {segment && (
          <p style={{ marginTop: "0.75rem", color: "#5a6278" }}>
            Segment #{segment.id} — {segment.original_filename} — {segment.status}
          </p>
        )}
      </section>

      {segment && (
        <>
          <section className="panel">
            <h2>Video</h2>
            <video controls src={videoUrl(segment.id, segment.original_filename || "segment.mp4")} />
            <div className="actions-row">
              <button onClick={() => void handleAnalyze()} disabled={loading}>
                {loading ? "Running pipeline…" : "Analyze / Generate / Validate"}
              </button>
            </div>
          </section>

          <div className="grid-2">
            <section className="panel">
              <h2>Observations</h2>
              {!observations?.actions?.length ? (
                <p style={{ color: "#5a6278" }}>No observations yet. Run analysis.</p>
              ) : (
                <ul className="obs-list">
                  {observations.actions.map((a, i) => (
                    <li key={i}>
                      <strong>{a.verb}</strong> {a.object}
                      {a.hand !== "unknown" && <> — {a.hand} hand</>}
                      {a.evidence && <div style={{ color: "#5a6278", fontSize: "0.9rem" }}>{a.evidence}</div>}
                    </li>
                  ))}
                </ul>
              )}
              {observations?.summary && <p>{observations.summary}</p>}
              {observations?.confidence != null && (
                <p style={{ color: "#5a6278", fontSize: "0.9rem" }}>
                  Observation confidence: {(observations.confidence * 100).toFixed(0)}%
                </p>
              )}
            </section>

            <section className="panel">
              <h2>Generated label</h2>
              <textarea value={editLabel} onChange={(e) => setEditLabel(e.target.value)} />
              <div className="actions-row">
                <button className="secondary" onClick={() => void handleCopy()} disabled={!editLabel}>
                  Copy
                </button>
                <button onClick={() => void handleSaveReview()} disabled={loading || !editLabel}>
                  Save review
                </button>
              </div>
              <textarea
                placeholder="Reviewer note (optional)"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                style={{ marginTop: "0.75rem", minHeight: "60px" }}
              />
            </section>
          </div>

          <section className="panel">
            <h2>Validation</h2>
            {!validation ? (
              <p style={{ color: "#5a6278" }}>Run analysis to see validation results.</p>
            ) : (
              <>
                {pipeline && (
                  <p style={{ color: "#5a6278", fontSize: "0.9rem" }}>
                    Pipeline {pipeline.pipeline_version ?? "v3"} · Vision calls:{" "}
                    {pipeline.vision_api_calls ?? 1} · AI corrections:{" "}
                    {pipeline.ai_correction_calls ?? 0}
                  </p>
                )}
                <p>
                  Recommendation: <strong>{validation.recommendation.toUpperCase()}</strong>
                  {" · "}
                  Confidence: {(validation.confidence * 100).toFixed(0)}%
                </p>
                <p>
                  Deterministic rules:{" "}
                  <span className={`badge ${validation.deterministic.passed ? "pass" : "fail"}`}>
                    {validation.deterministic.passed ? "PASS" : "FAIL"}
                  </span>
                </p>
                {validation.deterministic.errors.map((e, i) => (
                  <div key={i} style={{ color: "#c92a2a" }}>
                    {e.type}: {e.message}
                  </div>
                ))}
                {validation.critic && (
                  <>
                    <p style={{ marginTop: "0.75rem" }}>
                      Local critic:{" "}
                      <span
                        className={`badge ${
                          validation.critic.result === "PASS"
                            ? "pass"
                            : validation.critic.result === "FAIL"
                              ? "fail"
                              : "uncertain"
                        }`}
                      >
                        {validation.critic.result}
                      </span>
                    </p>
                    <p>{validation.critic.summary}</p>
                    {validation.critic.violations.map((v, i) => (
                      <div key={i} style={{ color: "#c92a2a" }}>
                        {v.type}: {v.message}
                      </div>
                    ))}
                  </>
                )}
              </>
            )}
          </section>
        </>
      )}
    </div>
  );
}
