import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Video Score Recognizer | Esports Recognition Platform",
  description:
    "Esports scoreboard recognition, OCR extraction, and structured statistics dashboard for BGMI/PUBG broadcasts.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
