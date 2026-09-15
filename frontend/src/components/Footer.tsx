import React from "react";
import Link from "next/link";
import { Mail, MessageSquare } from "lucide-react";
import BrandLogo from "@/components/BrandLogo";

export default function Footer() {
  return (
    <footer className="border-t border-line bg-background py-10 px-4 sm:px-6 lg:px-8 text-xs text-muted">
      <div className="mx-auto max-w-7xl space-y-6">
        <div className="flex flex-col md:flex-row items-center justify-between gap-6">
          <BrandLogo size="sm" showWordmark={true} showVersion={true} />

          {/* Legal and Compliance Links */}
          <nav className="flex flex-wrap items-center justify-center gap-6 font-mono text-[11px] uppercase tracking-wider text-muted">
            <Link href="/terms" className="hover:text-cream transition-colors">
              Điều khoản dịch vụ
            </Link>
            <Link href="/privacy" className="hover:text-cream transition-colors">
              Chính sách bảo mật
            </Link>
            <Link href="/refund" className="hover:text-cream transition-colors">
              Chính sách hoàn tiền
            </Link>
          </nav>

          {/* Support Contacts */}
          <div className="flex items-center gap-4 font-mono text-[11px] text-cream/80">
            <a
              href="mailto:support@douyintrans.com"
              className="inline-flex items-center gap-1.5 hover:text-lime transition-colors"
              title="Email Hỗ trợ Khách hàng"
            >
              <Mail className="h-3.5 w-3.5 text-lime" />
              <span>support@douyintrans.com</span>
            </a>
            <span className="text-line">|</span>
            <span className="inline-flex items-center gap-1.5 text-muted">
              <MessageSquare className="h-3.5 w-3.5 text-lime" />
              <span>Hỗ trợ 24/7</span>
            </span>
          </div>
        </div>

        <div className="border-t border-line/50 pt-6 flex flex-col md:flex-row items-center justify-between gap-4 text-center md:text-left font-mono text-[10px] text-muted">
          <div>
            [LEGAL DISCLAIMER] Người dùng tự chịu trách nhiệm pháp lý đối với nội dung video xuất bản. douyintrans không lưu trữ vĩnh viễn nội dung của bên thứ ba.
          </div>
          <div className="tracking-widest uppercase text-muted-dark shrink-0">
            &copy; 2026 douyintrans &middot; ALL RIGHTS RESERVED
          </div>
        </div>
      </div>
    </footer>
  );
}

