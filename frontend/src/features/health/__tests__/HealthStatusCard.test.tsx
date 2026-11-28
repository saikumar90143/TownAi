import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as healthApi from "@/features/health/api";
import { HealthStatusCard } from "@/features/health/components/HealthStatusCard";

describe("HealthStatusCard", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("displays connected status when backend liveness returns ok", async () => {
    vi.spyOn(healthApi, "fetchBackendLiveness").mockResolvedValue({ status: "ok" });

    render(<HealthStatusCard />);

    await waitFor(() => {
      expect(screen.getByTestId("health-status")).toHaveTextContent(
        "Connected — /api/v1/health/live returned ok"
      );
    });
  });

  it("displays unreachable message when backend request fails", async () => {
    vi.spyOn(healthApi, "fetchBackendLiveness").mockRejectedValue(new Error("network"));

    render(<HealthStatusCard />);

    await waitFor(() => {
      expect(screen.getByTestId("health-status")).toHaveTextContent("Backend unreachable");
    });
  });
});
