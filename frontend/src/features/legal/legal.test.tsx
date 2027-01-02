import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import PrivacyPage from "@/app/(marketing)/privacy/page";
import TermsPage from "@/app/(marketing)/terms/page";
import { operator } from "@/lib/legal";

afterEach(() => vi.unstubAllEnvs());

function setOperator(name = "Juma Mwangi", email = "hello@ackgate.example") {
  vi.stubEnv("LEGAL_OPERATOR_NAME", name);
  vi.stubEnv("LEGAL_CONTACT_EMAIL", email);
}

describe("who runs this copy of Ackgate", () => {
  it("comes from the deployment's settings, not the code", () => {
    setOperator("  Juma Mwangi ", " hello@ackgate.example ");
    expect(operator()).toEqual({ name: "Juma Mwangi", email: "hello@ackgate.example" });
  });

  it("is missing, not invented, when the settings are not there", () => {
    expect(operator()).toBeNull();
  });

  it("refuses an address that is not one, so no page is published with it", () => {
    setOperator("Juma Mwangi", "hello at ackgate");
    expect(() => operator()).toThrow(/LEGAL_CONTACT_EMAIL/);
  });

  it("must be set for the live site, so the policy never goes out without a contact", () => {
    vi.stubEnv("VERCEL_ENV", "production");
    expect(() => operator()).toThrow(/LEGAL_OPERATOR_NAME/);
  });
});

describe("the privacy policy", () => {
  it("names who is responsible and how to reach them", () => {
    setOperator();
    render(<PrivacyPage />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Privacy");
    expect(screen.getAllByText(/Juma Mwangi/).length).toBeGreaterThan(0);
    const mail = screen.getAllByRole("link", { name: "hello@ackgate.example" })[0];
    expect(mail).toHaveAttribute("href", "mailto:hello@ackgate.example");
  });

  it("says plainly when this copy has no operator details", () => {
    render(<PrivacyPage />);
    expect(screen.getByText(/has not been given/)).toBeInTheDocument();
  });

  it("covers what is collected, who else handles it, how long it is kept and people's rights", () => {
    setOperator();
    render(<PrivacyPage />);
    for (const name of [
      "What we collect",
      "Why we use it",
      "Who else handles it",
      "How long it is kept",
      "Deleting your account",
      "Your rights",
      "Security",
      "Changes to this policy",
    ])
      expect(screen.getByRole("heading", { level: 2, name })).toBeInTheDocument();
  });

  it("promises only what the product does: the times match the code", () => {
    setOperator();
    const { container } = render(<PrivacyPage />);
    // backend migration 0025: a deleted organization's record goes after 12 months,
    // deleted-account markers after 30 days.
    expect(container).toHaveTextContent(/12 months/);
    expect(container).toHaveTextContent(/30 days/);
    expect(container).not.toHaveTextContent(/cookie banner|we sell/i);
  });
});

describe("the terms", () => {
  it("name the operator and the law that applies", () => {
    setOperator();
    render(<TermsPage />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Terms");
    expect(screen.getAllByText(/Juma Mwangi/).length).toBeGreaterThan(0);
    expect(screen.getByText(/laws of Kenya/)).toBeInTheDocument();
  });

  it("put the organization in charge of what its agents do", () => {
    setOperator();
    render(<TermsPage />);
    expect(screen.getByRole("heading", { level: 2, name: "Your agents and what they do" }));
  });
});
