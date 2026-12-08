import type { Metadata } from "next";
import "./globals.css";
import "@fontsource-variable/geist";
import "@fontsource/ibm-plex-mono/400.css";

export const metadata: Metadata = {
  title: "ComplianceIQ | Evidence-backed compliance intelligence",
  description: "Explore a functional enterprise compliance workspace for policy intelligence, evidence coverage, and audit preparation.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en-US"><body>{children}</body></html>;
}
