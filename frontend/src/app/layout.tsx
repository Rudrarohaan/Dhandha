import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Business Saathi — Kirana Bookkeeping",
  description: "AI-assisted double-entry bookkeeping for Indian kirana stores",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
