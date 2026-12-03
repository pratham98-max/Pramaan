import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import "../i18n";
import { Popup } from "./Popup";

describe("Popup Phase 0 shell", () => {
  it("renders empty state initially and loads mock result with tabs", () => {
    render(<Popup />);

    expect(screen.getByText("Ready to verify")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Load sample"));

    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "24");
    expect(screen.getByText("Likely misleading")).toBeInTheDocument();
    expect(screen.getByText("Key reasons")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Sources" }));
    expect(screen.getByText("Credible sources")).toBeInTheDocument();
    expect(screen.getByText(/BOOM Live/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Why" }));
    expect(screen.getByText("Branch signals")).toBeInTheDocument();
    expect(screen.getByText("Earlier visual appearance detected")).toBeInTheDocument();
  });

  it("switches UI language to Marathi", () => {
    render(<Popup />);

    const select = screen.getByLabelText("Interface language");
    fireEvent.change(select, { target: { value: "mr" } });

    expect(screen.getByText("तपासणीसाठी सज्ज")).toBeInTheDocument();
  });
});
