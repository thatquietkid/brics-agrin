// Centralized API client for all BRICS AgriN backend endpoints.
// Base URL is read from NEXT_PUBLIC_API_BASE_URL env variable — never hardcoded.

const BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

// ─── Types matching backend schemas ─────────────────────────────────────────

export interface DailyForecast {
  date: string;
  temperature_min_c: number;
  temperature_max_c: number;
  precipitation_mm: number;
  et0_mm: number;
}

export interface SoilData {
  ph: number | null;
  organic_carbon_percent: number | null;
  nitrogen_ppm: number | null;
  texture: string | null;
  cached: boolean;
}

export interface WeatherData {
  temperature_c: number | null;
  humidity_percent: number | null;
  rainfall_mm: number | null;
  soil_moisture_percent: number | null;
  et0_mm: number | null;
  daily_forecast: DailyForecast[];
  cached: boolean;
}

export interface EnvironmentResponse {
  lat: number;
  long: number;
  soil: SoilData;
  weather: WeatherData;
  fetched_at: string;
}

export interface DiagnosisPrediction {
  class: string;
  confidence: number;
}

export interface DiagnoseResponse {
  diagnostic_id: string;
  crop: string;
  image_path: string;
  top3: DiagnosisPrediction[];
}

export interface AdvisoryRequest {
  lat: number;
  long: number;
  diagnostic_id?: string | null;
  crop?: string | null;
  language: string;
}

export interface AdvisoryResponse {
  advisory_id: string;
  crop: string;
  advisory: string;
  language: string;
  created_at: string;
  sources: string[];
  context_summary: Record<string, unknown>;
}

// ─── Error types ────────────────────────────────────────────────────────────

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export class ValidationError extends ApiError {
  constructor(detail: unknown) {
    super(422, "validation_error", JSON.stringify(detail));
    this.name = "ValidationError";
  }
}

export class ServiceUnavailableError extends ApiError {
  constructor(detail: unknown) {
    super(503, "service_unavailable", JSON.stringify(detail));
    this.name = "ServiceUnavailableError";
  }
}

export class NotFoundError extends ApiError {
  constructor(detail: unknown) {
    super(404, "not_found", JSON.stringify(detail));
    this.name = "NotFoundError";
  }
}

// ─── Internal helpers ────────────────────────────────────────────────────────

async function handleResponse<T>(res: Response): Promise<T> {
  if (res.ok) return res.json() as Promise<T>;

  let detail: unknown = "Unknown error";
  try {
    detail = await res.json();
  } catch {
    detail = await res.text();
  }

  if (res.status === 422) throw new ValidationError(detail);
  if (res.status === 404) throw new NotFoundError(detail);
  if (res.status === 503) throw new ServiceUnavailableError(detail);
  throw new ApiError(res.status, "api_error", String(detail));
}

// ─── Public API functions ────────────────────────────────────────────────────

export async function getEnvironment(
  lat: number,
  long: number
): Promise<EnvironmentResponse> {
  const url = `${BASE_URL}/v1/environment?lat=${lat}&long=${long}`;
  const res = await fetch(url, { cache: "no-store" });
  return handleResponse<EnvironmentResponse>(res);
}

export async function diagnoseImage(
  file: File
): Promise<DiagnoseResponse> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE_URL}/v1/diagnose`, {
    method: "POST",
    body: form,
  });
  return handleResponse<DiagnoseResponse>(res);
}

export async function getAdvisory(
  payload: AdvisoryRequest
): Promise<AdvisoryResponse> {
  const res = await fetch(`${BASE_URL}/v1/advisory`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  return handleResponse<AdvisoryResponse>(res);
}

// ─── Utility ────────────────────────────────────────────────────────────────

/** Format a PlantVillage class name like "Tomato___Early_blight" to "Tomato: Early Blight" */
export function formatClassName(raw: string): string {
  const parts = raw.split("___");
  if (parts.length === 1) return raw.replace(/_/g, " ");
  const crop = parts[0].replace(/_/g, " ");
  const condition = parts.slice(1).join(" ").replace(/_/g, " ");
  return condition.toLowerCase() === "healthy"
    ? `${crop} — Healthy`
    : `${crop}: ${condition}`;
}
