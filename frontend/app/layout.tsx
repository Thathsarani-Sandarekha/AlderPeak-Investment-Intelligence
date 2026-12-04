import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AlderPeak | Acquisition Intelligence",
  description: "Residential property acquisition analysis, market evidence, and investment screening reports.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
