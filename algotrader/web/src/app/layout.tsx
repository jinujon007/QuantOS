import type { Metadata } from "next";
import Link from "next/link";
import { Geist, Geist_Mono } from "next/font/google";
import { Toaster } from "@/components/ui/sonner";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "AlgoTrader",
  description:
    "Build your own trading strategy without code. Backtest it, paper trade it, run it.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <header className="border-b">
          <nav className="mx-auto flex w-full max-w-4xl items-center justify-between px-6 py-3">
            <Link href="/" className="font-semibold tracking-tight">
              AlgoTrader
            </Link>
            <div className="flex gap-4 text-sm">
              <Link href="/dashboard" className="text-muted-foreground hover:text-foreground">
                Dashboard
              </Link>
              <Link href="/strategies" className="text-muted-foreground hover:text-foreground">
                Strategies
              </Link>
              <Link href="/deployments" className="text-muted-foreground hover:text-foreground">
                Paper trading
              </Link>
              <Link href="/account" className="text-muted-foreground hover:text-foreground">
                Account
              </Link>
            </div>
          </nav>
        </header>
        {children}
        <Toaster />
      </body>
    </html>
  );
}
