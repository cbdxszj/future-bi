import "./globals.css";
import type { ReactNode } from "react";

export const metadata = {
  title: "Future BI",
  description: "Lightweight invoice analytics platform"
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
