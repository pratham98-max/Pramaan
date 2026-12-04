import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { HeatmapOverlay } from "../components/HeatmapOverlay";
import i18n from "../i18n";
import { Popup } from "./Popup";

describe("Popup Phase 8 full UI", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("en");
  });
  it("renders empty state, loads demo presets, opens feedback sheet, and closes on Esc", () => {
    render(<Popup />);

    expect(screen.getByText("Ready to verify")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Demo: Misleading (MR)"));

    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "24");
    expect(screen.getByText("Likely misleading")).toBeInTheDocument();
    expect(screen.getByText("Key reasons")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Sources" }));
    expect(screen.getByText("Credible sources")).toBeInTheDocument();
    expect(screen.getByText(/BOOM Live/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Why" }));
    expect(screen.getByText("Branch signals")).toBeInTheDocument();
    expect(screen.getByText("Earlier visual appearance detected")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Result" }));
    fireEvent.click(screen.getByText("Report wrong result"));
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Submit feedback"));
    expect(screen.getByText("Feedback queued for review. Thank you.")).toBeInTheDocument();
  });

  it("loads uncertain demo preset with notice and switches UI language to Marathi", () => {
    render(<Popup />);

    fireEvent.click(screen.getByText("Demo: Uncertain"));
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "50");
    expect(
      screen.getByText("We couldn't find reliable sources on this yet. Treat with caution.")
    ).toBeInTheDocument();

    const select = screen.getByLabelText("Interface language");
    fireEvent.change(select, { target: { value: "mr" } });
    expect(screen.getByText("मुख्य कारणे")).toBeInTheDocument();
  });

  it("toggles HeatmapOverlay original view", () => {
    render(
      <HeatmapOverlay
        originalUrl="data:image/png;base64,iVBORw0KGgo="
        overlayBase64="iVBORw0KGgo="
        altText="Attention concentrated in upper-left"
      />
    );

    expect(screen.getByText("Attention concentrated in upper-left")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Show original"));
    expect(screen.getByText("Show heatmap")).toBeInTheDocument();
  });
});
