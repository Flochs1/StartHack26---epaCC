"use client";

import { useState, useRef, useCallback, type DragEvent } from "react";
import { FileUp, X, CheckCircle, AlertTriangle } from "lucide-react";
import { uploadFile } from "@/lib/api";

/* ─── Target table options ────────────────────────────────────────────── */

const TARGET_TABLES = [
  { value: "", label: "Auto-detect" },
  { value: "patients", label: "Patients" },
  { value: "encounters", label: "Encounters" },
  { value: "diagnoses", label: "Diagnoses" },
  { value: "procedures", label: "Procedures" },
  { value: "medications", label: "Medications" },
  { value: "lab_results", label: "Lab Results" },
  { value: "vitals", label: "Vitals" },
] as const;

/* ─── Upload status type ──────────────────────────────────────────────── */

type UploadStatus =
  | { state: "idle" }
  | { state: "uploading" }
  | { state: "success"; jobId: string }
  | { state: "error"; message: string };

/* ─── Component ───────────────────────────────────────────────────────── */

interface UploadModalProps {
  onClose: () => void;
}

export default function UploadModal({ onClose }: UploadModalProps) {
  const [file, setFile] = useState<File | null>(null);
  const [facilityId, setFacilityId] = useState("default");
  const [targetTable, setTargetTable] = useState("");
  const [status, setStatus] = useState<UploadStatus>({ state: "idle" });
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  /* File selection helpers */
  const selectFile = useCallback((f: File) => {
    setFile(f);
    setStatus({ state: "idle" });
  }, []);

  const handleDrop = useCallback(
    (e: DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      setDragOver(false);
      const dropped = e.dataTransfer.files[0];
      if (dropped) selectFile(dropped);
    },
    [selectFile],
  );

  const handleDragOver = useCallback((e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOver(true);
  }, []);

  const handleDragLeave = useCallback(() => setDragOver(false), []);

  /* Upload handler */
  const handleUpload = async () => {
    if (!file) return;
    setStatus({ state: "uploading" });

    try {
      const result = await uploadFile(
        file,
        facilityId || "default",
        targetTable || undefined,
      );
      setStatus({ state: "success", jobId: result.job_id ?? "unknown" });
    } catch (err) {
      setStatus({
        state: "error",
        message: err instanceof Error ? err.message : "Upload failed",
      });
    }
  };

  /* Close on backdrop click */
  const handleBackdropClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget) onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm"
      onClick={handleBackdropClick}
    >
      <div className="relative w-full max-w-lg rounded-xl border border-card-border bg-card p-6 shadow-2xl">
        {/* Close button */}
        <button
          onClick={onClose}
          className="absolute right-4 top-4 rounded-md p-1 text-muted transition-colors hover:bg-muted-bg hover:text-foreground"
          aria-label="Close upload modal"
        >
          <X size={20} />
        </button>

        {/* Title */}
        <h2 className="mb-1 text-lg font-bold text-foreground">
          Upload Data File
        </h2>
        <p className="mb-5 text-sm text-muted">
          Drop a CSV, Excel, or HL7 file to import into the harmonization
          pipeline.
        </p>

        {/* ── Dropzone ─────────────────────────────────────────────────── */}
        <div
          onDrop={handleDrop}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onClick={() => inputRef.current?.click()}
          className={`flex cursor-pointer flex-col items-center justify-center gap-3 rounded-lg border-2 border-dashed p-8 transition-colors ${
            dragOver
              ? "border-primary bg-primary-light/60"
              : file
                ? "border-success bg-success-light/40"
                : "border-card-border bg-muted-bg/50 hover:border-primary/50 hover:bg-primary-light/30"
          }`}
        >
          <FileUp
            size={32}
            className={dragOver ? "text-primary" : file ? "text-success" : "text-muted"}
          />
          {file ? (
            <div className="text-center">
              <p className="text-sm font-semibold text-foreground">
                {file.name}
              </p>
              <p className="text-xs text-muted">
                {(file.size / 1024).toFixed(1)} KB — click or drop to replace
              </p>
            </div>
          ) : (
            <div className="text-center">
              <p className="text-sm font-medium text-foreground">
                Drag and drop your file here
              </p>
              <p className="text-xs text-muted">or click to browse</p>
            </div>
          )}
          <input
            ref={inputRef}
            type="file"
            className="hidden"
            accept=".csv,.xlsx,.xls,.hl7,.json"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) selectFile(f);
            }}
          />
        </div>

        {/* ── Fields ───────────────────────────────────────────────────── */}
        <div className="mt-5 grid grid-cols-2 gap-4">
          {/* Facility ID */}
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted">
              Facility ID
            </label>
            <input
              type="text"
              value={facilityId}
              onChange={(e) => setFacilityId(e.target.value)}
              placeholder="default"
              className="w-full rounded-lg border border-card-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/60 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
            />
          </div>

          {/* Target table */}
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted">
              Target Table{" "}
              <span className="font-normal opacity-70">(optional)</span>
            </label>
            <select
              value={targetTable}
              onChange={(e) => setTargetTable(e.target.value)}
              className="w-full rounded-lg border border-card-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
            >
              {TARGET_TABLES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* ── Status feedback ──────────────────────────────────────────── */}
        {status.state === "success" && (
          <div className="mt-4 flex items-center gap-2 rounded-lg bg-success-light px-4 py-3 text-sm font-medium text-success">
            <CheckCircle size={16} />
            Upload complete — Job ID:{" "}
            <code className="font-mono text-xs">{status.jobId}</code>
          </div>
        )}

        {status.state === "error" && (
          <div className="mt-4 flex items-center gap-2 rounded-lg bg-danger-light px-4 py-3 text-sm font-medium text-danger">
            <AlertTriangle size={16} />
            {status.message}
          </div>
        )}

        {/* ── Actions ──────────────────────────────────────────────────── */}
        <div className="mt-6 flex items-center justify-end gap-3">
          <button
            onClick={onClose}
            className="rounded-lg border border-card-border px-4 py-2 text-sm font-medium text-muted transition-colors hover:bg-muted-bg"
          >
            Cancel
          </button>
          <button
            onClick={handleUpload}
            disabled={!file || status.state === "uploading"}
            className="flex items-center gap-2 rounded-lg bg-primary px-5 py-2 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {status.state === "uploading" ? (
              <>
                <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                Uploading...
              </>
            ) : (
              <>
                <FileUp size={16} />
                Upload
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
