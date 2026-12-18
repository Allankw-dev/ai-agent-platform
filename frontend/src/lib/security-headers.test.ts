import { describe, expect, it } from "vitest";

import { contentSecurityPolicy, securityHeaders } from "@/lib/security-headers";

const ENV = {
  apiUrl: "https://api.ackgate.example",
  supabaseUrl: "https://abcd.supabase.co",
  development: false,
};
const policy = (env = ENV) => {
  const rules = new Map<string, string[]>();
  for (const rule of contentSecurityPolicy(env).split(";")) {
    const [name, ...values] = rule.trim().split(/\s+/);
    if (name) rules.set(name, values);
  }
  return rules;
};

describe("the browser security headers", () => {
  it("talks only to the API and Supabase, and loads nothing from elsewhere", () => {
    const rules = policy();
    expect(rules.get("default-src")).toEqual(["'self'"]);
    expect(rules.get("connect-src")).toEqual([
      "'self'",
      "https://api.ackgate.example",
      "https://abcd.supabase.co",
    ]);
    expect(rules.get("object-src")).toEqual(["'none'"]);
    expect(rules.get("base-uri")).toEqual(["'self'"]);
    expect(rules.get("form-action")).toEqual(["'self'"]);
  });

  it("cannot be shown inside another site's page", () => {
    expect(policy().get("frame-ancestors")).toEqual(["'none'"]);
    expect(securityHeaders(ENV)).toContainEqual({ key: "X-Frame-Options", value: "DENY" });
  });

  it("allows eval and the reloader only while developing", () => {
    expect(policy().get("script-src")).not.toContain("'unsafe-eval'");
    const dev = policy({ ...ENV, development: true });
    expect(dev.get("script-src")).toContain("'unsafe-eval'");
    expect(dev.get("connect-src")).toContain("ws:");
  });

  it("keeps addresses to their origin, so a path cannot widen or break the policy", () => {
    const rules = policy({ ...ENV, apiUrl: "https://api.example/v1; script-src *" });
    expect(rules.get("connect-src")).toContain("https://api.example");
    expect(rules.get("script-src")).not.toContain("*");
  });

  it("leaves out an address that is missing or not an address", () => {
    expect(policy({ ...ENV, supabaseUrl: "", apiUrl: "nonsense" }).get("connect-src")).toEqual([
      "'self'",
    ]);
  });

  it("sends the other headers every page should have", () => {
    const names = securityHeaders(ENV).map((header) => header.key);
    for (const name of [
      "Content-Security-Policy",
      "X-Content-Type-Options",
      "Referrer-Policy",
      "Permissions-Policy",
      "Strict-Transport-Security",
    ])
      expect(names).toContain(name);
  });

  it("keeps other sites from reaching into a page or loading its files (found by OWASP ZAP)", () => {
    const value = (key: string) => securityHeaders(ENV).find((header) => header.key === key)?.value;
    expect(value("Cross-Origin-Opener-Policy")).toBe("same-origin");
    expect(value("Cross-Origin-Resource-Policy")).toBe("same-origin");
  });
});
