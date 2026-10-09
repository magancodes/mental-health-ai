import { IBM_Plex_Mono, Inter } from "next/font/google";
import ThemeProvider, { THEME_BOOT_SCRIPT } from "@/components/ThemeProvider";
import "./globals.css";

const sans = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const mono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata = {
  title: "Karma AI",
  description:
    "The structured psychiatric assessment layer between patient intake and clinician judgment.",
};

export const viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F6F8F9" },
    { media: "(prefers-color-scheme: dark)", color: "#10161a" },
  ],
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }} />
      </head>
      <body className="font-sans bg-ink text-fg antialiased" data-theme="clinician">
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  );
}
