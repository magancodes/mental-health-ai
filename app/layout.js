import { Cormorant_Garamond, JetBrains_Mono, Poppins } from "next/font/google";
import "./globals.css";

const cormorant = Cormorant_Garamond({
  subsets: ["latin"],
  weight: ["300", "400", "500"],
  style: ["normal", "italic"],
  variable: "--font-cormorant",
  display: "swap",
});

/* Gilroy is commercial; Poppins is the closest free geometric match.
   Drop licensed Gilroy files in /public/fonts/Gilroy/ to override. */
const gilroy = Poppins({
  subsets: ["latin"],
  weight: ["300", "400", "500", "600", "700"],
  variable: "--font-gilroy",
  display: "swap",
});

const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono", display: "swap" });

export const metadata = {
  title: "Karma AI",
  description: "The structured psychiatric assessment layer between patient intake and clinician judgment.",
};

export const viewport = {
  themeColor: "#F3EBE0",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" className={`${cormorant.variable} ${gilroy.variable} ${mono.variable}`}>
      <body className="font-gilroy bg-ink text-fg antialiased">{children}</body>
    </html>
  );
}
