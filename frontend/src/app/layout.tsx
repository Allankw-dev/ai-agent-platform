import type { Metadata } from "next";

import { Providers } from "@/components/providers";
import { SITE_DESCRIPTION, SITE_NAME, searchVerification, siteUrl } from "@/lib/site";
import { THEME_SCRIPT } from "@/lib/theme";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: siteUrl(),
  title: { default: "Ackgate", template: "%s | Ackgate" },
  description: SITE_DESCRIPTION,
  // The picture is app/opengraph-image.tsx; Next adds it to every page.
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    title: SITE_NAME,
    description: SITE_DESCRIPTION,
  },
  twitter: { card: "summary_large_image" },
  verification: searchVerification(),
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
