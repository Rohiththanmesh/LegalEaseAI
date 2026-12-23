import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { Providers } from "@/components/layout/providers";
import { AppNavbar } from "@/components/layout/app-navbar";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "LegalEaseAI — Plain-Language Contract Review",
  description:
    "Upload contracts and agreements, run OCR on scans, extract clauses, track deadlines, and ask grounded questions with exact source citations.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className={inter.className}>
        <Providers>
          <a href="#main-content" className="skip-link">
            Skip to main content
          </a>
          <div className="flex min-h-screen flex-col">
            <AppNavbar />
            <main id="main-content" className="flex-1">
              {children}
            </main>
          </div>
        </Providers>
      </body>
    </html>
  );
}
