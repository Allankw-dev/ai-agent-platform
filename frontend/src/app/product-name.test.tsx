import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import AuthLayout from "@/app/(auth)/layout";
import { metadata } from "@/app/layout";
import { SiteFooter } from "@/components/site-footer";

describe("product name", () => {
  it("is in the browser tab title", () => {
    expect(metadata.title).toEqual({ default: "Ackgate", template: "%s | Ackgate" });
  });

  it("is on the sign-in pages", () => {
    render(<AuthLayout>form</AuthLayout>);
    expect(screen.getByRole("link", { name: "Ackgate" })).toHaveAttribute("href", "/");
  });

  it("is in the footer", () => {
    render(<SiteFooter />);
    expect(screen.getByText(/^Ackgate is in active development/)).toBeInTheDocument();
  });
});
