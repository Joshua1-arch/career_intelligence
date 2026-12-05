import type { Metadata } from "next";
import "./globals.css";
import { AppNav } from "@/components/AppNav";

export const metadata: Metadata = {
  title: "Career Intelligence — Opportunity & Profile Matching",
  description:
    "Multi-source job discovery, Master Career Profile verification, AI opportunity matching, and country eligibility transparency.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <AppNav />
        {children}
      </body>
    </html>
  );
}
