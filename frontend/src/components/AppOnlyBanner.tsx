"use client";

import { Download, MonitorSmartphone } from "lucide-react";

/** Shown on web workspace pages — pipeline runs only on Windows App. */
export default function AppOnlyBanner() {
  return (
    <div className="rounded-2xl border border-lime/30 bg-lime/5 p-5 sm:p-6 space-y-3">
      <div className="flex items-start gap-3">
        <MonitorSmartphone className="h-5 w-5 text-lime flex-shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-sans text-sm font-bold text-cream">
            Xử lý video chỉ chạy trên Windows App
          </p>
          <p className="font-mono text-[11px] text-muted leading-relaxed">
            Web dùng để giới thiệu, đăng nhập và nạp phút. Tải App về máy → đăng nhập cùng tài khoản → dịch &amp; lồng tiếng (1 credit = 1 phút, tài khoản mới tặng 10 phút).
          </p>
        </div>
      </div>
      <a
        href="/api/app/download"
        className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-5 py-2.5 font-mono text-xs font-bold uppercase tracking-wider glow-lime transition-all"
      >
        <Download className="h-4 w-4" />
        Tải App Windows
      </a>
    </div>
  );
}
