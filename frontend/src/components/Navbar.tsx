"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import {
  Download,
  LogIn,
  CreditCard,
  LogOut,
  Video,
  Folder,
  Film,
  ArrowRight,
  Home,
} from "lucide-react";
import BrandLogo from "@/components/BrandLogo";
import { getDownloadUrl } from "@/lib/api";

export default function Navbar() {
  const pathname = usePathname();
  const { account, isLoggedIn, openAuthModal, openPayOSModal, logout } = useAuth();

  const isLanding = pathname === "/" || pathname === "/next" || pathname === "/next/";

  return (
    <header className="sticky top-0 z-50 w-full border-b border-line/60 bg-background/85 backdrop-blur-xl transition-all">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        {/* Brand */}
        <div className="flex items-center gap-6">
          <Link href="/" className="group flex items-center transition-all">
            <BrandLogo size="md" showWordmark={true} showVersion={true} />
          </Link>

          {/* Navigation Mode */}
          {isLanding ? (
            <nav className="hidden md:flex items-center gap-5 ml-4 text-[11px] font-mono uppercase tracking-widest text-muted">
              <a href="#demo" className="text-lime hover:text-cream transition-colors flex items-center gap-1.5">
                <span className="h-1.5 w-1.5 rounded-full bg-lime shadow-[0_0_6px_#C5F26E]" />
                Video Mẫu
              </a>
              <a href="#how-it-works" className="hover:text-cream transition-colors">
                Quy trình
              </a>
              <a href="#features" className="hover:text-cream transition-colors">
                Tính năng
              </a>
              <a href="#compare" className="hover:text-cream transition-colors">
                So sánh
              </a>
              <a href="#pricing" className="hover:text-cream transition-colors">
                Bảng giá
              </a>
              <a href="#faq" className="hover:text-cream transition-colors">
                FAQ
              </a>
            </nav>
          ) : (
            <nav className="flex items-center gap-2 text-xs font-medium">
              <Link
                href="/dich-le"
                className={`flex items-center gap-2 rounded-full px-3.5 py-1.5 transition-all text-xs font-mono uppercase tracking-wider ${
                  pathname.startsWith("/dich-le")
                    ? "bg-evergreen text-lime border border-lime/30 shadow-[0_0_12px_rgba(197,242,110,0.15)]"
                    : "text-muted hover:text-cream border border-transparent"
                }`}
              >
                <Video className="h-3.5 w-3.5" />
                Dịch link lẻ
              </Link>
              <Link
                href="/kenh"
                className={`flex items-center gap-2 rounded-full px-3.5 py-1.5 transition-all text-xs font-mono uppercase tracking-wider ${
                  pathname.startsWith("/kenh")
                    ? "bg-evergreen text-lime border border-lime/30 shadow-[0_0_12px_rgba(197,242,110,0.15)]"
                    : "text-muted hover:text-cream border border-transparent"
                }`}
              >
                <Folder className="h-3.5 w-3.5" />
                Quản lý kênh
              </Link>
              <Link
                href="/kho-video"
                className={`flex items-center gap-2 rounded-full px-3.5 py-1.5 transition-all text-xs font-mono uppercase tracking-wider ${
                  pathname.startsWith("/kho-video")
                    ? "bg-evergreen text-lime border border-lime/30 shadow-[0_0_12px_rgba(197,242,110,0.15)]"
                    : "text-muted hover:text-cream border border-transparent"
                }`}
              >
                <Film className="h-3.5 w-3.5" />
                Kho video
              </Link>
              <Link
                href="/"
                className="hidden xl:flex items-center gap-1.5 text-muted hover:text-cream px-3 py-1.5 text-[11px] font-mono uppercase tracking-wider transition-colors ml-2"
                title="Về trang chủ"
              >
                <Home className="h-3.5 w-3.5" />
                Trang chủ
              </Link>
            </nav>
          )}
        </div>

        {/* Right side actions */}
        <div className="flex items-center gap-3">
          {/* Windows Download */}
          <a
            href={getDownloadUrl()}
            className="hidden sm:inline-flex items-center gap-2 rounded-full glow-dark-btn px-4 py-2 text-xs font-mono uppercase tracking-wider text-cream transition-all"
          >
            <Download className="h-3.5 w-3.5 text-lime" />
            <span>App Windows</span>
          </a>

          {/* Landing vs In-Tool CTA */}
          {isLanding ? (
            isLoggedIn ? (
              <Link
                href="/dich-le"
                className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-5 py-2 text-xs font-bold font-mono uppercase tracking-wider glow-lime glow-lime-hover shadow-md transition-all"
              >
                <span>Vào Tool</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            ) : (
              <div className="flex items-center gap-2">
                <button
                  onClick={() => openAuthModal("login")}
                  className="rounded-full px-4 py-2 text-xs font-mono uppercase tracking-wider text-muted hover:text-cream transition-colors"
                >
                  Đăng nhập
                </button>
                <button
                  onClick={() => openAuthModal("register")}
                  className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-5 py-2 text-xs font-bold font-mono uppercase tracking-wider glow-lime glow-lime-hover shadow-md transition-all"
                >
                  <span>Dùng Thử Miễn Phí</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            )
          ) : (
            isLoggedIn && account ? (
              <div className="flex items-center gap-2.5">
                {/* Email Subtle (Desktop only) */}
                {account.email && (
                  <span className="hidden xl:inline-block text-[11px] font-mono text-muted/70 truncate max-w-[130px]" title={account.email}>
                    {account.email}
                  </span>
                )}

                {/* Credit Badge */}
                <div className="flex items-center gap-2 bg-evergreen-dark border border-line px-3 py-1.5 rounded-full text-xs font-mono">
                  <span
                    className={`inline-block h-2 w-2 rounded-full ${
                      (account.credits + account.free_remaining) > 0
                        ? "bg-lime shadow-[0_0_6px_#C5F26E]"
                        : "bg-amber-400 animate-pulse shadow-[0_0_6px_#FBBF24]"
                    }`}
                  />
                  <span className="font-bold text-cream">
                    {account.credits} <span className="text-[10px] text-lime uppercase font-semibold">CREDIT</span>
                    {account.free_remaining > 0 && (
                      <span className="text-[10px] text-muted ml-1 font-normal">
                        (+{account.free_remaining} Free)
                      </span>
                    )}
                  </span>
                </div>

                {/* Top-up Button */}
                <button
                  onClick={openPayOSModal}
                  className="inline-flex items-center gap-1 rounded-full bg-lime hover:bg-lime-hover text-background px-3.5 py-1.5 text-xs font-mono font-bold uppercase tracking-wider glow-lime transition-all"
                >
                  <span>+ Nạp</span>
                </button>

                {/* Logout Button */}
                <button
                  onClick={logout}
                  className="rounded-full p-1.5 text-muted hover:text-cream hover:bg-evergreen-dark transition-all"
                  title="Đăng xuất"
                >
                  <LogOut className="h-4 w-4" />
                </button>
              </div>
            ) : (
              <button
                onClick={() => openAuthModal("login")}
                className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-4 py-2 text-xs font-bold font-mono uppercase tracking-wider glow-lime glow-lime-hover shadow-md transition-all"
              >
                <LogIn className="h-3.5 w-3.5" />
                Đăng nhập
              </button>
            )
          )}
        </div>
      </div>
    </header>
  );
}
