import {
  getEnvironment,
  diagnoseImage,
  getAdvisory,
  formatClassName,
  ValidationError,
  ServiceUnavailableError,
  NotFoundError,
  ApiError,
} from "../lib/api";

// Mock global fetch
const mockFetch = jest.fn();
global.fetch = mockFetch;

beforeEach(() => {
  mockFetch.mockReset();
});

// ─── formatClassName ─────────────────────────────────────────────────────────

describe("formatClassName", () => {
  it("formats a disease class name", () => {
    expect(formatClassName("Tomato___Early_blight")).toBe("Tomato: Early blight");
  });

  it("formats a healthy class name", () => {
    expect(formatClassName("Apple___healthy")).toBe("Apple — Healthy");
  });

  it("formats single-segment names", () => {
    expect(formatClassName("Soybean_healthy")).toBe("Soybean healthy");
  });
});

// ─── getEnvironment ─────────────────────────────────────────────────────────

describe("getEnvironment", () => {
  it("returns parsed JSON on 200", async () => {
    const mockData = { lat: 28.6, long: 77.2, soil: {}, weather: {}, fetched_at: "" };
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => mockData,
    });
    const result = await getEnvironment(28.6, 77.2);
    expect(result).toEqual(mockData);
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining("/v1/environment"),
      expect.any(Object)
    );
  });

  it("throws ServiceUnavailableError on 503", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 503,
      json: async () => ({ detail: { error: "upstream_down" } }),
    });
    await expect(getEnvironment(28.6, 77.2)).rejects.toBeInstanceOf(ServiceUnavailableError);
  });
});

// ─── diagnoseImage ───────────────────────────────────────────────────────────

describe("diagnoseImage", () => {
  it("sends FormData and returns response on 200", async () => {
    const mockResponse = {
      diagnostic_id: "abc-123",
      crop: "tomato",
      image_path: "/storage/abc.jpg",
      top3: [],
    };
    mockFetch.mockResolvedValueOnce({ ok: true, json: async () => mockResponse });
    const file = new File(["data"], "leaf.jpg", { type: "image/jpeg" });
    const result = await diagnoseImage(file);
    expect(result).toEqual(mockResponse);
    const [url, opts] = mockFetch.mock.calls[0];
    expect(url).toContain("/v1/diagnose");
    expect(opts.method).toBe("POST");
    expect(opts.body).toBeInstanceOf(FormData);
  });

  it("throws ValidationError on 422", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 422,
      json: async () => ({ detail: "bad file" }),
    });
    const file = new File(["data"], "leaf.jpg", { type: "image/jpeg" });
    await expect(diagnoseImage(file)).rejects.toBeInstanceOf(ValidationError);
  });
});

// ─── getAdvisory ─────────────────────────────────────────────────────────────

describe("getAdvisory", () => {
  it("returns parsed advisory on 200", async () => {
    const mockAdvisory = {
      advisory_id: "xyz", crop: "potato", advisory: "## Plan", language: "en",
      created_at: "2026-08-22T11:00:00Z", sources: ["potato_ipm.md"], context_summary: {},
    };
    mockFetch.mockResolvedValueOnce({ ok: true, json: async () => mockAdvisory });
    const result = await getAdvisory({ lat: 28.6, long: 77.2, language: "en" });
    expect(result).toEqual(mockAdvisory);
  });

  it("throws ServiceUnavailableError on 503", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 503,
      json: async () => ({ detail: { error: "advisory_service_unavailable" } }),
    });
    await expect(getAdvisory({ lat: 28.6, long: 77.2, language: "en" })).rejects.toBeInstanceOf(
      ServiceUnavailableError
    );
  });
});
