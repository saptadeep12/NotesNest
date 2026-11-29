import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("SITE_URL", () => {
  it("uses the configured canonical origin", async () => {
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", "https://notesnest.example.com/path");
    vi.resetModules();

    const { SITE_URL } = await import("./config");

    expect(SITE_URL).toBe("https://notesnest.example.com");
  });

  it("defaults to the local development origin", async () => {
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", undefined);
    vi.resetModules();

    const { SITE_URL } = await import("./config");

    expect(SITE_URL).toBe("http://localhost:3000");
  });
});
