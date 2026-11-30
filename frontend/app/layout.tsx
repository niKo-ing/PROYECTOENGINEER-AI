import type { Metadata } from "next";
import "./globals.css";

import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { CompareBar } from "@/components/product/compare-bar";
import { CompareProvider } from "@/components/product/compare-provider";
import { Providers } from "@/components/providers";
import { THEME_SCRIPT } from "@/lib/theme";

export const metadata: Metadata = {
  title: "TodoBarato AI — Comparador de precios",
  description: "Compara precios de productos entre tiendas, revisa ofertas y sigue su historial de precios.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    // suppressHydrationWarning: el script del <head> pone la clase «dark» antes de que React hidrate.
    <html lang="es" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-screen antialiased">
        <CompareProvider>
          <Providers>
            <div className="group/shell flex min-h-screen flex-col has-[.chat-page]:h-dvh has-[.chat-page]:min-h-0 has-[.chat-page]:overflow-hidden">
              <SiteHeader />
              <main className="min-h-0 min-w-0 flex-1">{children}</main>
              <SiteFooter />
              <CompareBar />
            </div>
          </Providers>
        </CompareProvider>
      </body>
    </html>
  );
}
