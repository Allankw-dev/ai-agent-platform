import type { Metadata } from "next";

import { Providers } from "@/components/providers";
import { THEME_SCRIPT } from "@/lib/theme";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Ackgate", template: "%s | Ackgate" },
  description:
    "Build AI agents, connect your tools, and approve what matters. Every action is validated, permissioned and logged.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The script below may change data-theme before React loads, which is not a mistake.
    <html lang="en" data-theme="dark" className="h-full antialiased" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      {/* Browser extensions (Grammarly, password managers) add attributes to <body> before React
          loads. suppressHydrationWarning ignores that one element's attributes only. */}
      <body className="flex min-h-full flex-col" suppressHydrationWarning>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
