import type { Metadata } from "next";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import Link from "next/link";
import "./globals.css";

// Fonts are bundled locally (no Google Fonts request), so the app also works offline.

export const metadata: Metadata = {
  title: "SahiDisha — wrong-side riding detector",
  description:
    "Turns ordinary road video into evidence of wrong-side two-wheeler riding and finds the missing U-turn that causes it.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <header className="sticky top-0 z-[1000] print:hidden border-b border-stone-200 bg-white/90 backdrop-blur">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
            <Link href="/" className="flex items-center gap-2.5">
              <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand text-white">
                <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2.4}>
                  <path d="M5 12h12M13 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              <span className="leading-tight">
                <span className="block text-[15px] font-semibold tracking-tight">SahiDisha</span>
                <span className="block text-[11px] text-slate-500">Wrong-side riding, measured</span>
              </span>
            </Link>
            <nav className="flex items-center gap-1 text-sm">
              <Link href="/" className="rounded-lg px-3 py-2 text-slate-600 hover:bg-stone-100 hover:text-slate-900">
                Dashboard
              </Link>
              <Link href="/live" className="rounded-lg px-3 py-2 text-slate-600 hover:bg-stone-100 hover:text-slate-900">
                <span className="mr-1 inline-block h-1.5 w-1.5 rounded-full bg-red-600 align-middle" />
                Live
              </Link>
              <Link href="/map" className="rounded-lg px-3 py-2 text-slate-600 hover:bg-stone-100 hover:text-slate-900">
                Map
              </Link>
              <Link href="/new" className="btn-primary ml-1">
                + New analysis
              </Link>
            </nav>
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8 print:max-w-none print:p-0">{children}</main>
        <footer className="print:hidden border-t border-stone-200 py-5 text-center text-xs text-slate-500">
          SahiDisha · Road Safety Hackathon PoC · Theme: Protecting Two-Wheeler Riders and Pedestrians
        </footer>
      </body>
    </html>
  );
}
