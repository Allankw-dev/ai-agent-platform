/**
 * Who runs this copy of Ackgate, for the privacy policy and the terms. It comes from the
 * deployment's settings (LEGAL_OPERATOR_NAME, LEGAL_CONTACT_EMAIL, read when the pages are built),
 * never from the code: the code is public, and anyone may run their own copy.
 */

export type Operator = { name: string; email: string };

/** The date the current wording of both documents took effect. Change it with the wording. */
export const LEGAL_UPDATED = "2 January 2027";

const EMAIL = /^[^\s@<>"]+@[^\s@<>"]+\.[^\s@<>"]+$/;

/**
 * The operator, or null where this copy has none set. The live site (VERCEL_ENV=production) must
 * have both, and an address that is not one always fails, so the build stops instead of publishing
 * a policy nobody can be reached through.
 */
export function operator(env: NodeJS.ProcessEnv = process.env): Operator | null {
  const name = env.LEGAL_OPERATOR_NAME?.trim() ?? "";
  const email = env.LEGAL_CONTACT_EMAIL?.trim() ?? "";
  if (email && !EMAIL.test(email)) {
    throw new Error("LEGAL_CONTACT_EMAIL must be a plain email address.");
  }
  if (name && email) return { name, email };
  if (env.VERCEL_ENV === "production") {
    throw new Error("Set LEGAL_OPERATOR_NAME and LEGAL_CONTACT_EMAIL for the live site.");
  }
  return null;
}
