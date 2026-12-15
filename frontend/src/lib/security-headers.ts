/**
 * Headers for every page (wired in next.config.ts). The policy names the only places the page may
 * talk to: itself, the API and Supabase. Scripts and styles may be inline because Next.js writes
 * its own inline scripts (and lib/theme.ts adds one); a nonce would make every page dynamic, which
 * costs the speed of prerendered pages. External scripts stay blocked.
 */
type Env = { apiUrl: string; supabaseUrl: string; development: boolean };
type Header = { key: string; value: string };

/** Only the scheme, host and port: nothing in an address can add a rule of its own. */
function origin(address: string): string[] {
  try {
    const url = new URL(address);
    return url.protocol === "https:" || url.protocol === "http:" ? [url.origin] : [];
  } catch {
    return [];
  }
}

export function contentSecurityPolicy({ apiUrl, supabaseUrl, development }: Env): string {
  const rules: Record<string, string[]> = {
    "default-src": ["'self'"],
    "script-src": ["'self'", "'unsafe-inline'", ...(development ? ["'unsafe-eval'"] : [])],
    "style-src": ["'self'", "'unsafe-inline'"],
    "img-src": ["'self'", "data:", "blob:"],
    "font-src": ["'self'"],
    "connect-src": [
      "'self'",
      ...origin(apiUrl),
      ...origin(supabaseUrl),
      ...(development ? ["ws:"] : []),
    ],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
  };
  return Object.entries(rules)
    .map(([name, values]) => `${name} ${[...new Set(values)].join(" ")}`)
    .join("; ");
}

export function securityHeaders(env: Env): Header[] {
  return [
    { key: "Content-Security-Policy", value: contentSecurityPolicy(env) },
    { key: "X-Frame-Options", value: "DENY" },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
    // Browsers ignore it over plain http (localhost); once hosted, it keeps every visit on https.
    { key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" },
  ];
}
