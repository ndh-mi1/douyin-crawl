"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useAuth } from "@/context/AuthContext";
import { getDownloadUrl } from "@/lib/api";
import {
  Download,
  ArrowRight,
  CheckCircle2,
  Video,
  Layers,
  Sliders,
  Volume2,
  Sparkles,
  Check,
  ChevronDown,
  Upload,
  Film,
} from "lucide-react";

const faqList = [
  {
    q: "Video Douyin dài bao lâu thì xử lý được?",
    a: "Trên bản Web, hệ thống hỗ trợ video tối đa 180 giây (3 phút) để đảm bảo tốc độ và tài nguyên xử lý ổn định. Nếu bạn có nhu cầu làm video dài hơn (5-10 phút hoặc dài hơn), bạn có thể tải bản Windows App để xử lý trực tiếp trên máy tính mà không bị giới hạn thời lượng.",
  },
  {
    q: "Nếu xử lý video bị lỗi thì có bị mất credit không?",
    a: "Hoàn toàn không. Hệ thống áp dụng nguyên tắc thành công mới trừ credit: credit chỉ bị trừ sau khi video hoàn thành 100% và sẵn sàng tải về. Nếu quá trình tải video từ Douyin hoặc render gặp sự cố, credit sẽ không bị trừ (hoặc được hoàn lại ngay lập tức).",
  },
  {
    q: "Video sau khi render xong được lưu trữ trong bao lâu?",
    a: "Video thành phẩm được lưu trữ trên hệ thống trong vòng 24 giờ để bạn có thể xem lại hoặc tải về. Sau 24 giờ, hệ thống sẽ tự động dọn dẹp sạch sẽ để giải phóng tài nguyên và bảo vệ quyền riêng tư cho nội dung của bạn.",
  },
  {
    q: "Tôi có cần tự lấy API Gemini để dùng không?",
    a: "Trên bản Web, bạn không cần làm gì cả — toàn bộ chi phí AI (ASR, Gemini dịch thuật, Edge TTS) đã được tích hợp trọn gói trong credit. Trên bản Windows App, bạn có thể nhập Gemini API Key miễn phí của chính bạn để cá nhân hóa văn phong và không phụ thuộc hệ thống.",
  },
  {
    q: "Bản Windows App có dễ cài đặt không?",
    a: "Rất đơn giản. Bản Windows App được đóng gói portable (Zero-Setup), đã tích hợp sẵn công cụ xử lý video FFmpeg. Bạn chỉ cần tải về, giải nén file ZIP và nhấp đúp vào file Chay-App.bat là sử dụng được ngay, không cần cài đặt môi trường phức tạp.",
  },
  {
    q: "Tôi có thể thanh toán bằng những hình thức nào?",
    a: "Hệ thống hỗ trợ thanh toán tự động qua VietQR PayOS. Bạn có thể dùng bất kỳ ứng dụng ngân hàng hoặc ví điện tử (MoMo, ZaloPay, Viettel Money...) quét mã QR, credit sẽ được cộng vào tài khoản ngay lập tức trong vài giây.",
  },
];

export default function HomePage() {
  const { isLoggedIn, openAuthModal, openPayOSModal } = useAuth();
  const [openFaqIndex, setOpenFaqIndex] = useState<number | null>(0);

  const toggleFaq = (idx: number) => {
    setOpenFaqIndex(openFaqIndex === idx ? null : idx);
  };

  return (
    <div className="relative space-y-24 pb-24 pt-6 overflow-hidden">
      {/* Ambient background lighting */}
      <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[900px] h-[400px] bg-lime/[0.06] blur-[150px] rounded-full pointer-events-none -z-10" />
      <div className="absolute top-[35%] right-0 w-[600px] h-[450px] bg-evergreen-light/[0.10] blur-[140px] rounded-full pointer-events-none -z-10" />
      <div className="absolute bottom-20 left-0 w-[500px] h-[400px] bg-lime/[0.04] blur-[130px] rounded-full pointer-events-none -z-10" />

      {/* 1. HERO SECTION: OUTCOME-FIRST */}
      <section className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="relative rounded-[32px] bg-cream text-evergreen-dark p-8 sm:p-14 lg:p-20 shadow-[0_20px_60px_-15px_rgba(0,0,0,0.6),0_0_45px_rgba(197,242,110,0.14)] border border-cream-dark/90 overflow-hidden">
          {/* Subtle Grid Accent */}
          <div className="absolute top-0 right-0 w-80 h-80 bg-lime/15 rounded-bl-[160px] pointer-events-none z-0" />

          <div className="relative z-10 space-y-8">
            {/* Metadata Header Row */}
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-evergreen-dark/15 pb-5">
              <div className="flex items-center gap-2 font-mono text-[10px] sm:text-xs uppercase tracking-widest font-semibold text-evergreen">
                <span className="h-2 w-2 rounded-full bg-lime border border-evergreen-dark shadow-[0_0_8px_#C5F26E]" />
                <span>DOUYINTRANS 2.0 &middot; AI VIDEO CREATOR TOOL</span>
              </div>
              <span className="font-mono text-[10px] text-muted-dark uppercase tracking-wider">
                XUẤT BẢN REELS &middot; TIKTOK &middot; SHORTS
              </span>
            </div>

            {/* Outcome-First Headline */}
            <div className="space-y-4 max-w-4xl">
              <h1 className="text-3xl sm:text-5xl lg:text-6xl xl:text-7xl font-black uppercase tracking-tightest leading-[1.02] text-evergreen-dark font-sans">
                Biến Video Douyin Tiếng Trung <br className="hidden sm:inline" />
                <span className="underline decoration-lime decoration-4 underline-offset-8">Thành Video Tiếng Việt</span>
              </h1>
            </div>

            {/* Subheadline & Trust Points */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 pt-2 items-end">
              <div className="lg:col-span-7 space-y-5">
                <p className="text-sm sm:text-base lg:text-lg text-evergreen leading-relaxed font-normal max-w-2xl">
                  Tự động dịch lời thoại, lồng tiếng Việt, giữ nhạc nền và xuất video 9:16 sẵn sàng cho Reels &amp; Shorts.
                </p>

                {/* 3 Trust Points */}
                <div className="flex flex-wrap items-center gap-x-6 gap-y-2.5 font-mono text-xs uppercase tracking-wider text-muted-dark pt-1">
                  <span className="flex items-center gap-2 text-evergreen font-bold">
                    <CheckCircle2 className="h-4 w-4 text-evergreen-dark" />
                    1 video dùng thử miễn phí
                  </span>
                  <span className="flex items-center gap-2 text-evergreen font-bold">
                    <CheckCircle2 className="h-4 w-4 text-evergreen-dark" />
                    Không cần cài đặt
                  </span>
                  <span className="flex items-center gap-2 text-evergreen font-bold">
                    <CheckCircle2 className="h-4 w-4 text-evergreen-dark" />
                    Tự động xử lý &amp; xuất MP4
                  </span>
                </div>
              </div>

              {/* CTAs */}
              <div className="lg:col-span-5 flex flex-col sm:flex-row lg:flex-col gap-3 justify-end">
                {isLoggedIn ? (
                  <Link
                    href="/dich-le"
                    className="group inline-flex items-center justify-between gap-3 rounded-full bg-lime hover:bg-lime-hover text-background pl-7 pr-3 py-3 font-mono text-xs font-bold uppercase tracking-wider glow-lime glow-lime-hover shadow-lg transition-all"
                  >
                    <span>VÀO TOOL WORKSPACE</span>
                    <span className="btn-icon-pill h-8 w-8 bg-background text-lime">
                      <ArrowRight className="h-4 w-4" />
                    </span>
                  </Link>
                ) : (
                  <button
                    onClick={() => openAuthModal("register")}
                    className="group inline-flex items-center justify-between gap-3 rounded-full bg-lime hover:bg-lime-hover text-background pl-7 pr-3 py-3 font-mono text-xs font-bold uppercase tracking-wider glow-lime glow-lime-hover shadow-lg transition-all"
                  >
                    <span>DÙNG THỬ 1 VIDEO MIỄN PHÍ</span>
                    <span className="btn-icon-pill h-8 w-8 bg-background text-lime">
                      <ArrowRight className="h-4 w-4" />
                    </span>
                  </button>
                )}

                <a
                  href={getDownloadUrl()}
                  className="group inline-flex items-center justify-center gap-2 rounded-full glow-dark-btn text-cream px-6 py-3 font-mono text-xs font-semibold uppercase tracking-wider transition-all"
                >
                  <Download className="h-3.5 w-3.5 text-lime transition-transform group-hover:-translate-y-0.5" />
                  <span>TẢI APP WINDOWS</span>
                </a>
              </div>
            </div>

            {/* Bottom Subtle Technology Credentials Bar */}
            <div className="pt-6 border-t border-evergreen-dark/15 flex flex-wrap items-center justify-between gap-4 font-mono text-[10px] uppercase tracking-widest text-muted-dark">
              <span className="text-evergreen font-bold flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-evergreen-dark" />
                NỀN TẢNG CÔNG NGHỆ CHUYÊN BIỆT:
              </span>
              <span>ASR: Faster-Whisper</span>
              <span>&middot;</span>
              <span>AI Polish: Gemini 3.6</span>
              <span>&middot;</span>
              <span>TTS: NamMinh Neural</span>
              <span>&middot;</span>
              <span>Audio: Sidechain Ducking</span>
              <span>&middot;</span>
              <span>Format: 9:16 Vertical</span>
            </div>
          </div>
        </div>
      </section>

      {/* 2. VIDEO DEMO — BẰNG CHỨNG BÁN HÀNG THỰC TẾ (SALES PROOF) */}
      <section id="demo" className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 scroll-mt-24">
        <div className="rounded-[32px] bg-card border border-line p-6 sm:p-10 lg:p-12 shadow-[0_20px_50px_rgba(0,0,0,0.5)] overflow-hidden relative">
          {/* Subtle ambient blur */}
          <div className="absolute top-0 right-1/4 w-96 h-96 bg-lime/[0.03] blur-[100px] pointer-events-none -z-10" />

          {/* Section Header */}
          <div className="text-center max-w-2xl mx-auto mb-8 space-y-2">
            <div className="inline-flex items-center gap-2 font-mono text-[10px] uppercase tracking-widest text-lime bg-lime/10 px-3 py-1 rounded-full border border-lime/20">
              <span className="h-1.5 w-1.5 rounded-full bg-lime animate-pulse" />
              BẰNG CHỨNG ĐẦU RA THỰC TẾ
            </div>
            <h2 className="text-2xl sm:text-4xl font-black uppercase tracking-tight text-cream font-sans">
              Xem Kết Quả Thực Tế
            </h2>
            <p className="text-xs sm:text-sm text-muted font-normal">
              Từ video Douyin tiếng Trung &rarr; video tiếng Việt hoàn chỉnh.
            </p>

            {/* Before -> After Visual Indicator */}
            <div className="pt-3 flex items-center justify-center gap-2 sm:gap-4 font-mono text-[11px] text-muted flex-wrap">
              <span className="px-3 py-1 rounded-full bg-background border border-line text-muted-light">
                ORIGINAL: Video Douyin Tiếng Trung
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-lime" />
              <span className="px-3 py-1 rounded-full bg-lime/15 border border-lime/40 text-lime font-bold">
                TRANSLATED: Lồng Tiếng Việt + Sub 9:16
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 items-center">
            {/* Left: Video Player Mockup (9:16 vertical phone style) */}
            <div className="lg:col-span-5 flex justify-center">
              <div className="relative w-full max-w-[300px] sm:max-w-[320px] rounded-[32px] p-2.5 bg-gradient-to-b from-[#1F2723] to-[#121614] border border-line/80 shadow-[0_25px_60px_-15px_rgba(0,0,0,0.9),0_0_30px_rgba(197,242,110,0.08)]">
                {/* Phone speaker notch */}
                <div className="absolute top-4 left-1/2 -translate-x-1/2 w-16 h-1.5 bg-background/90 rounded-full z-20 pointer-events-none" />

                {/* Video container */}
                <div className="relative rounded-[22px] overflow-hidden bg-black aspect-[9/16] shadow-inner">
                  <video
                    controls
                    playsInline
                    preload="metadata"
                    poster="/demo_cover.jpg"
                    className="w-full h-full object-cover"
                  >
                    <source src="/demo.mp4" type="video/mp4" />
                    <source src="/api/demo/video" type="video/mp4" />
                    Trình duyệt của bạn không hỗ trợ phát video MP4.
                  </video>
                </div>

                {/* Status indicator under player */}
                <div className="mt-2.5 pb-1 text-center">
                  <span className="inline-flex items-center gap-1.5 font-mono text-[10px] text-muted uppercase tracking-widest">
                    <span className="h-1.5 w-1.5 rounded-full bg-lime animate-pulse shadow-[0_0_6px_#C5F26E]" />
                    File MP4 Thực Tế &middot; 720×1280 (9:16)
                  </span>
                </div>
              </div>
            </div>

            {/* Right: Key Outcome Highlights */}
            <div className="lg:col-span-7 space-y-6">
              <div className="space-y-2">
                <h3 className="text-xl sm:text-2xl font-bold uppercase tracking-tight text-cream font-sans">
                  Chất Lượng Video Sau Khi Xử Lý
                </h3>
                <p className="text-xs sm:text-sm text-muted leading-relaxed font-normal">
                  Không cần thao tác cắt ghép phức tạp. DouyinTrans tự động thực hiện trọn vẹn toàn bộ chuỗi công việc từ bóc tách âm thanh, dịch thuật, lồng tiếng cho tới in phụ đề chuẩn kích thước.
                </p>
              </div>

              {/* 4 Outcome Highlights Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div className="bento-tile space-y-1.5">
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="text-muted uppercase tracking-wider">LỒNG TIẾNG // VOICE</span>
                    <span className="text-lime font-bold">NAMMINH NEURAL</span>
                  </div>
                  <p className="text-xs text-cream font-medium">
                    Giọng đọc truyền cảm, phát âm tròn vành rõ chữ, nhịp điệu tự nhiên khớp theo từng câu thoại.
                  </p>
                </div>

                <div className="bento-tile space-y-1.5">
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="text-muted uppercase tracking-wider">ÂM THANH // DUCKING</span>
                    <span className="text-lime font-bold">GIỮ NHẠC NỀN 22%</span>
                  </div>
                  <p className="text-xs text-cream font-medium">
                    Tự động dìm nhạc nền khi có thuyết minh tiếng Việt và đẩy nhạc lên khi hết câu nói.
                  </p>
                </div>

                <div className="bento-tile space-y-1.5">
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="text-muted uppercase tracking-wider">PHỤ ĐỀ // FORMAT</span>
                    <span className="text-lime font-bold">CHUẨN 9:16 DỌC</span>
                  </div>
                  <p className="text-xs text-cream font-medium">
                    Che kín phụ đề Trung cũ và tự động căn giữa phụ đề tiếng Việt, không bị che khuất trên Reels.
                  </p>
                </div>

                <div className="bento-tile space-y-1.5">
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="text-muted uppercase tracking-wider">BẢN QUYỀN // BRAND</span>
                    <span className="text-lime font-bold">CAPSULE BADGE</span>
                  </div>
                  <p className="text-xs text-cream font-medium">
                    Gắn huy hiệu @handle kèm avatar kênh tinh tế ở mép trên, định vị thương hiệu chuyên nghiệp.
                  </p>
                </div>
              </div>

              {/* Action Buttons */}
              <div className="pt-2 flex flex-wrap items-center gap-3">
                <Link
                  href="/dich-le"
                  className="group inline-flex items-center justify-between gap-3 rounded-full bg-lime hover:bg-lime-hover text-background px-6 py-3 font-mono text-xs font-bold uppercase tracking-wider glow-lime transition-all shadow-md"
                >
                  <span>DỊCH VIDEO CỦA BẠN NGAY</span>
                  <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
                </Link>

                <a
                  href="/demo.mp4"
                  download="douyintrans_demo_sample.mp4"
                  className="inline-flex items-center gap-2 rounded-full glow-dark-btn text-cream px-5 py-3 font-mono text-xs font-semibold uppercase tracking-wider transition-all"
                >
                  <Download className="h-3.5 w-3.5 text-lime" />
                  <span>TẢI FILE MP4 KẾT QUẢ (38 MB)</span>
                </a>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 3. SECTION MỚI: QUY TRÌNH 3 BƯỚC (HOW IT WORKS) */}
      <section id="how-it-works" className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 scroll-mt-24">
        <div className="flex flex-col md:flex-row md:items-end justify-between mb-10 pb-4 border-b border-line gap-4">
          <div>
            <span className="font-mono text-[10px] uppercase tracking-widest text-lime">
              [ QUY TRÌNH ]
            </span>
            <h2 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream mt-1 font-sans">
              Từ Video Trung &rarr; Video Việt Chỉ Với 3 Bước
            </h2>
          </div>
          <span className="font-mono text-xs text-muted">
            HOÀN TOÀN TỰ ĐỘNG &middot; XUẤT FILE MP4 SAU VÀI PHÚT
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* Step 1 */}
          <div className="surface-card p-7 space-y-5 border border-line/70 flex flex-col justify-between">
            <div className="space-y-3">
              <div className="flex items-center justify-between font-mono">
                <span className="text-lime font-black text-2xl">[01]</span>
                <Upload className="h-5 w-5 text-muted" />
              </div>
              <h3 className="text-lg font-bold uppercase text-cream font-sans">
                Tải hoặc nhập video
              </h3>
              <p className="text-xs text-muted leading-relaxed font-normal">
                Dán đường link chia sẻ video từ ứng dụng Douyin hoặc chọn file MP4 có sẵn từ máy tính cá nhân của bạn.
              </p>
            </div>
            <div className="pt-3 border-t border-line/50 font-mono text-[10px] text-muted-light uppercase tracking-wider">
              HỖ TRỢ LINK V.DOUYIN HOẶC FILE MP4
            </div>
          </div>

          {/* Step 2 */}
          <div className="surface-card p-7 space-y-5 border border-line/70 flex flex-col justify-between">
            <div className="space-y-3">
              <div className="flex items-center justify-between font-mono">
                <span className="text-lime font-black text-2xl">[02]</span>
                <Sparkles className="h-5 w-5 text-lime" />
              </div>
              <h3 className="text-lg font-bold uppercase text-cream font-sans">
                AI tự động xử lý
              </h3>
              <p className="text-xs text-muted leading-relaxed font-normal">
                Hệ thống tự động nhận diện lời thoại &rarr; dịch thuật câu từ &rarr; lồng tiếng NamMinh &rarr; hòa âm ducking &rarr; tạo phụ đề.
              </p>
            </div>
            <div className="pt-3 border-t border-line/50 font-mono text-[10px] text-lime uppercase tracking-wider">
              100% TỰ ĐỘNG &middot; KHÔNG CẦN CHỈNH SỬA TAY
            </div>
          </div>

          {/* Step 3 */}
          <div className="surface-card p-7 space-y-5 border border-line/70 flex flex-col justify-between">
            <div className="space-y-3">
              <div className="flex items-center justify-between font-mono">
                <span className="text-lime font-black text-2xl">[03]</span>
                <Film className="h-5 w-5 text-muted" />
              </div>
              <h3 className="text-lg font-bold uppercase text-cream font-sans">
                Nhận video MP4
              </h3>
              <p className="text-xs text-muted leading-relaxed font-normal">
                Xem trước trực tuyến và tải về video định dạng dọc 9:16 hoàn chỉnh kèm ảnh bìa, sẵn sàng đăng tải lên Reels, Shorts, TikTok.
              </p>
            </div>
            <div className="pt-3 border-t border-line/50 font-mono text-[10px] text-muted-light uppercase tracking-wider">
              ĐỊNH DẠNG 9:16 &middot; KÈM ẢNH BÌA VIỆT HÓA
            </div>
          </div>
        </div>
      </section>

      {/* 4. TÍNH NĂNG CỐT LÕI (BENEFITS-DRIVEN) */}
      <section id="features" className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 scroll-mt-24">
        <div className="flex flex-col md:flex-row md:items-end justify-between mb-10 pb-4 border-b border-line gap-4">
          <div>
            <span className="font-mono text-[10px] uppercase tracking-widest text-lime">
              [ TÍNH NĂNG ]
            </span>
            <h2 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream mt-1 font-sans">
              Công Nghệ Tạo Nên Video Chuẩn Xịn
            </h2>
          </div>
          <span className="font-mono text-xs text-muted">
            TẬP TRUNG VÀO TRẢI NGHIỆM NGƯỜI XEM
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Feature 01 */}
          <div className="double-bezel">
            <div className="double-bezel-inner p-8 space-y-6 flex flex-col justify-between">
              <div className="space-y-4">
                <div className="flex items-center justify-between font-mono text-xs">
                  <span className="text-lime font-bold">01 // AI TRANSLATION</span>
                  <span className="text-muted tracking-widest uppercase">NLP ENGINE</span>
                </div>
                <h3 className="text-xl font-bold uppercase tracking-tight text-cream font-sans">
                  Dịch Tiếng Trung Thành Tiếng Việt Tự Nhiên
                </h3>
                <p className="text-xs text-muted leading-relaxed font-normal">
                  AI tự động nhận diện lời thoại, dịch và trau chuốt câu từ để phù hợp với cách nói tự nhiên của người Việt, loại bỏ văn phong máy móc.
                </p>
              </div>
              <div className="pt-4 border-t border-line/50 font-mono text-[10px] uppercase tracking-wider text-lime">
                Faster-Whisper &middot; Gemini &middot; Translation Pipeline
              </div>
            </div>
          </div>

          {/* Feature 02 */}
          <div className="double-bezel">
            <div className="double-bezel-inner p-8 space-y-6 flex flex-col justify-between">
              <div className="space-y-4">
                <div className="flex items-center justify-between font-mono text-xs">
                  <span className="text-lime font-bold">02 // VOICE &amp; AUDIO</span>
                  <span className="text-muted tracking-widest uppercase">ACOUSTIC DUCKING</span>
                </div>
                <h3 className="text-xl font-bold uppercase tracking-tight text-cream font-sans">
                  Lồng Tiếng Việt, Giữ Lại Nhạc Nền
                </h3>
                <p className="text-xs text-muted leading-relaxed font-normal">
                  Giọng Việt tự động khớp theo từng câu thoại trong khi nhạc nền gốc được giữ lại và giảm âm lượng khi có lời nói.
                </p>
              </div>
              <div className="pt-4 border-t border-line/50 font-mono text-[10px] uppercase tracking-wider text-lime">
                NamMinh Neural &middot; Audio Ducking 22%
              </div>
            </div>
          </div>

          {/* Feature 03 */}
          <div className="double-bezel">
            <div className="double-bezel-inner p-8 space-y-6 flex flex-col justify-between">
              <div className="space-y-4">
                <div className="flex items-center justify-between font-mono text-xs">
                  <span className="text-lime font-bold">03 // SUBTITLE</span>
                  <span className="text-muted tracking-widest uppercase">9:16 BLUR MASK</span>
                </div>
                <h3 className="text-xl font-bold uppercase tracking-tight text-cream font-sans">
                  Phụ Đề Việt Sạch, Chuẩn Khung 9:16
                </h3>
                <p className="text-xs text-muted leading-relaxed font-normal">
                  Tự động che phụ đề Trung cũ và đặt phụ đề Việt đúng vị trí để video phù hợp với Reels, Shorts và TikTok.
                </p>
              </div>
              <div className="pt-4 border-t border-line/50 font-mono text-[10px] uppercase tracking-wider text-lime">
                Tự Động Che Sub Cũ &middot; Căn Giữa Dải Mờ
              </div>
            </div>
          </div>

          {/* Feature 04 */}
          <div className="double-bezel">
            <div className="double-bezel-inner p-8 space-y-6 flex flex-col justify-between">
              <div className="space-y-4">
                <div className="flex items-center justify-between font-mono text-xs">
                  <span className="text-lime font-bold">04 // CREATOR WORKFLOW</span>
                  <span className="text-muted tracking-widest uppercase">REELS ENGINE</span>
                </div>
                <h3 className="text-xl font-bold uppercase tracking-tight text-cream font-sans">
                  Tự Động Hóa Quy Trình Làm Reels
                </h3>
                <p className="text-xs text-muted leading-relaxed font-normal">
                  Hỗ trợ xử lý nhiều nguồn video và xuất nội dung theo format dọc 9:16, giảm đáng kể thao tác thủ công khi quản lý kênh.
                </p>
              </div>
              <div className="pt-4 border-t border-line/50 font-mono text-[10px] uppercase tracking-wider text-lime">
                Hỗ Trợ Xử Lý Nội Dung Từ Nhiều Kênh Douyin
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 5. COMPARISON: WEB VS WINDOWS APP */}
      <section id="compare" className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 scroll-mt-24">
        <div className="rounded-[32px] card-spotlight p-8 sm:p-12 space-y-8">
          <div className="flex flex-col md:flex-row md:items-end justify-between border-b border-line pb-5 gap-3">
            <div>
              <span className="font-mono text-[10px] uppercase tracking-widest text-lime">
                [ SO SÁNH PHIÊN BẢN ]
              </span>
              <h2 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream font-sans mt-1">
                Lựa Chọn Nền Tảng Phù Hợp
              </h2>
            </div>
            <span className="font-mono text-xs text-muted">
              CHUNG HỆ THỐNG TÀI KHOẢN &amp; PAYOS CREDIT
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Web Platform */}
            <div className="rounded-2xl card-spotlight p-6 space-y-5 flex flex-col justify-between">
              <div className="space-y-4">
                <div className="flex items-center justify-between font-mono text-xs">
                  <span className="text-muted uppercase tracking-wider">NỀN TẢNG ONLINE</span>
                  <span className="text-lime font-mono text-[10px] uppercase bg-lime/10 px-2.5 py-0.5 rounded-full border border-lime/30 font-bold shadow-[0_0_8px_rgba(197,242,110,0.2)]">ONLINE CLOUD</span>
                </div>
                <h3 className="text-lg font-bold uppercase text-cream font-sans">Dùng Ngay Trên Trình Duyệt</h3>
                <ul className="space-y-2.5 font-mono text-xs text-muted">
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> Xử lý trực tiếp trên trình duyệt, không cần máy cấu hình cao
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> Phù hợp video ngắn dưới 180 giây
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> Tự động xóa file sau 24 giờ để đảm bảo quyền riêng tư
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> Tặng 1 video trải nghiệm ngay khi đăng ký
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> Không cần cài đặt bất kỳ phần mềm nào
                  </li>
                </ul>
              </div>

              <Link
                href="/dich-le"
                className="w-full text-center rounded-full glow-dark-btn py-3 font-mono text-xs font-bold uppercase tracking-wider text-cream transition-colors"
              >
                Mở Tool Web
              </Link>
            </div>

            {/* Windows App */}
            <div className="rounded-2xl card-spotlight p-6 space-y-5 flex flex-col justify-between border border-line/70 hover:border-lime/40">
              <div className="space-y-4">
                <div className="flex items-center justify-between font-mono text-xs">
                  <span className="text-muted uppercase tracking-wider">ỨNG DỤNG MÁY TÍNH</span>
                  <span className="text-lime font-mono text-[10px] uppercase bg-lime/10 px-2.5 py-0.5 rounded-full border border-lime/30 font-bold shadow-[0_0_8px_rgba(197,242,110,0.2)]">DESKTOP ENGINE</span>
                </div>
                <h3 className="text-lg font-bold uppercase text-cream font-sans">Xử Lý Trực Tiếp Trên Máy</h3>
                <ul className="space-y-2.5 font-mono text-xs text-muted">
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> <strong className="text-cream">Tích hợp sẵn FFmpeg</strong>, tải về giải nén nhấp đúp là dùng ngay
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> <strong className="text-cream">Không giới hạn thời lượng video</strong> (tùy ý theo cấu hình máy)
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> Không cần xếp hàng chờ tài nguyên máy chủ
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> Dữ liệu và API key cá nhân lưu trữ trực tiếp trên máy bạn
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="text-lime">&bull;</span> Phù hợp cho creator làm video số lượng lớn
                  </li>
                </ul>
              </div>

              <a
                href={getDownloadUrl()}
                className="w-full text-center rounded-full bg-lime hover:bg-lime-hover text-background py-3 font-mono text-xs font-bold uppercase tracking-wider glow-lime transition-all"
              >
                Tải App Windows
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* 6. PRICING: EDITORIAL DATA GRID */}
      <section id="pricing" className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 scroll-mt-24">
        <div className="flex flex-col md:flex-row md:items-end justify-between mb-8 pb-4 border-b border-line gap-3">
          <div>
            <span className="font-mono text-[10px] uppercase tracking-widest text-lime">
              [ BẢNG GIÁ ]
            </span>
            <h2 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream font-sans mt-1">
              Bảng Giá Nạp Credit Minh Bạch
            </h2>
          </div>
          <span className="font-mono text-xs text-muted">
            THANH TOÁN TỰ ĐỘNG VIETQR PAYOS
          </span>
        </div>

        {/* Credit Clarification Banner */}
        <div className="mb-8 rounded-2xl bg-evergreen-dark/70 border border-lime/30 p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="flex h-3 w-3 rounded-full bg-lime shadow-[0_0_8px_#C5F26E]" />
            <div>
              <div className="font-mono text-xs uppercase font-bold text-cream">
                QUY TẮC NẠP: 1 CREDIT = 1 VIDEO XỬ LÝ HOÀN CHỈNH
              </div>
              <div className="text-xs text-muted font-sans mt-0.5">
                Bản Web hỗ trợ video tối đa 180 giây. Hệ thống chỉ trừ credit khi video hoàn thành thành công.
              </div>
            </div>
          </div>
          <span className="font-mono text-[10px] uppercase tracking-wider text-lime bg-lime/10 px-3 py-1 rounded-full border border-lime/20 whitespace-nowrap">
            Không Rủi Ro &middot; Lỗi Hoàn Lại
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* Trial */}
          <div className="rounded-3xl card-spotlight p-7 space-y-6 flex flex-col justify-between">
            <div className="space-y-4">
              <span className="font-mono text-[10px] uppercase tracking-widest text-muted">TIER 01 // DÙNG THỬ</span>
              <div className="text-3xl font-mono font-bold text-cream">0 đ</div>
              <div className="font-mono text-xs text-lime">1 VIDEO TRẢI NGHIỆM</div>
              <p className="text-xs text-muted leading-relaxed font-normal">
                Tự động tặng khi đăng ký tài khoản mới. Trải nghiệm đầy đủ quy trình dịch lẻ.
              </p>
            </div>
            <button
              onClick={() => openAuthModal("register")}
              className="w-full rounded-full glow-dark-btn py-3 font-mono text-xs font-bold uppercase tracking-wider text-cream transition-colors"
            >
              Đăng Ký Nhận 1 Free
            </button>
          </div>

          {/* 50k - Featured */}
          <div className="rounded-3xl card-featured-glow p-7 space-y-6 flex flex-col justify-between">
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-widest text-lime font-bold">TIER 02 // PHỔ THÔNG</span>
                <span className="font-mono text-[9px] uppercase tracking-widest bg-lime text-background px-2.5 py-0.5 rounded-full font-bold shadow-[0_0_10px_#C5F26E]">PHỔ BIẾN</span>
              </div>
              <div className="text-3xl font-mono font-bold text-cream">50.000 đ</div>
              <div className="font-mono text-xs text-lime font-semibold">20 CREDITS (2.500 đ / CLIP)</div>
              <p className="text-xs text-muted leading-relaxed font-normal">
                Lựa chọn tiêu chuẩn để dịch lẻ các video viral Douyin hàng tuần.
              </p>
            </div>
            <button
              onClick={() => (isLoggedIn ? openPayOSModal() : openAuthModal("login"))}
              className="w-full rounded-full bg-lime hover:bg-lime-hover py-3 font-mono text-xs font-bold uppercase tracking-wider text-background glow-lime glow-lime-hover transition-all"
            >
              Nạp gói 50.000 đ
            </button>
          </div>

          {/* 100k */}
          <div className="rounded-3xl card-spotlight p-7 space-y-6 flex flex-col justify-between border border-line/70 hover:border-lime/40">
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-widest text-muted font-bold">TIER 03 // TIẾT KIỆM</span>
                <span className="font-mono text-[9px] uppercase tracking-widest bg-evergreen text-lime px-2.5 py-0.5 rounded-full border border-lime/30 font-bold">TIẾT KIỆM 20%</span>
              </div>
              <div className="text-3xl font-mono font-bold text-cream">100.000 đ</div>
              <div className="font-mono text-xs text-lime font-bold">50 CREDITS (2.000 đ / CLIP)</div>
              <p className="text-xs text-muted leading-relaxed font-normal">
                Giá tốt nhất dành cho các creator làm video Reels, Shorts số lượng lớn.
              </p>
            </div>
            <button
              onClick={() => (isLoggedIn ? openPayOSModal() : openAuthModal("login"))}
              className="w-full rounded-full glow-dark-btn py-3 font-mono text-xs font-bold uppercase tracking-wider text-cream transition-colors"
            >
              Nạp gói 100.000 đ
            </button>
          </div>
        </div>
      </section>

      {/* 7. FAQ: CÂU HỎI THƯỜNG GẶP */}
      <section id="faq" className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 scroll-mt-24">
        <div className="rounded-[32px] card-spotlight p-8 sm:p-12 space-y-8">
          <div className="flex flex-col md:flex-row md:items-end justify-between border-b border-line pb-5 gap-3">
            <div>
              <span className="font-mono text-[10px] uppercase tracking-widest text-lime">
                [ CÂU HỎI THƯỜNG GẶP ]
              </span>
              <h2 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream font-sans mt-1">
                Giải Đáp Thắc Mắc Phổ Biến
              </h2>
            </div>
            <span className="font-mono text-xs text-muted">
              HỖ TRỢ TRỰC TIẾP &middot; MINH BẠCH DỊCH VỤ
            </span>
          </div>

          <div className="space-y-4">
            {faqList.map((faq, idx) => {
              const isOpen = openFaqIndex === idx;
              return (
                <div
                  key={idx}
                  className={`rounded-2xl border transition-all overflow-hidden ${
                    isOpen
                      ? "bg-evergreen-dark/80 border-lime/40 shadow-[0_0_20px_rgba(197,242,110,0.06)]"
                      : "bg-card/60 border-line hover:border-line-light"
                  }`}
                >
                  <button
                    onClick={() => toggleFaq(idx)}
                    className="w-full flex items-center justify-between p-5 sm:p-6 text-left transition-colors"
                  >
                    <span className="font-sans font-bold text-sm sm:text-base text-cream pr-4">
                      {faq.q}
                    </span>
                    <ChevronDown
                      className={`h-5 w-5 text-lime shrink-0 transition-transform duration-200 ${
                        isOpen ? "rotate-180" : ""
                      }`}
                    />
                  </button>
                  {isOpen && (
                    <div className="px-5 sm:px-6 pb-6 pt-0 font-mono text-xs text-muted leading-relaxed border-t border-line/40 font-normal">
                      <p className="pt-4 font-sans text-xs sm:text-sm text-muted">
                        {faq.a}
                      </p>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* 8. COMMERCIAL COMPLIANCE & TRUST SECTION */}
      <section className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="rounded-3xl bg-card border border-line p-8 sm:p-10 space-y-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-line pb-6">
            <div>
              <span className="font-mono text-[10px] uppercase tracking-widest text-lime">
                [ TIN CẬY & PHÁP LÝ ]
              </span>
              <h3 className="text-xl sm:text-2xl font-bold uppercase tracking-tight text-cream mt-1 font-sans">
                Cam Kết Vận Hành & Quyền Lợi Khách Hàng
              </h3>
            </div>
            <div className="flex items-center gap-3">
              <span className="flex h-2 w-2 rounded-full bg-lime animate-pulse" />
              <span className="font-mono text-xs text-lime uppercase tracking-wider">Hỗ trợ kỹ thuật 24/7</span>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 font-mono text-xs">
            <div className="bento-tile space-y-3 p-5 hover:border-lime/30 transition-colors">
              <div className="font-bold text-cream uppercase flex items-center gap-2">
                <span className="text-lime">01 //</span> BẢO VỆ CREDIT
              </div>
              <p className="text-muted leading-relaxed font-sans">
                Áp dụng nguyên tắc thành công mới trừ credit. Nếu job lỗi hoặc video không render được, credit sẽ không bị trừ.
              </p>
              <Link href="/refund" className="inline-block text-lime hover:underline pt-1">
                Xem chính sách hoàn tiền &rarr;
              </Link>
            </div>

            <div className="bento-tile space-y-3 p-5 hover:border-lime/30 transition-colors">
              <div className="font-bold text-cream uppercase flex items-center gap-2">
                <span className="text-lime">02 //</span> TỰ ĐỘNG XÓA FILE 24H
              </div>
              <p className="text-muted leading-relaxed font-sans">
                Video tải về và file tạm trên server được tự động xóa sau 24 giờ kể từ lúc render để bảo vệ quyền riêng tư.
              </p>
              <Link href="/privacy" className="inline-block text-lime hover:underline pt-1">
                Xem chính sách bảo mật &rarr;
              </Link>
            </div>

            <div className="bento-tile space-y-3 p-5 hover:border-lime/30 transition-colors">
              <div className="font-bold text-cream uppercase flex items-center gap-2">
                <span className="text-lime">03 //</span> TRÁCH NHIỆM BẢN QUYỀN
              </div>
              <p className="text-muted leading-relaxed font-sans">
                Người dùng tự chịu trách nhiệm về bản quyền và mục đích sử dụng nội dung khi xuất bản lên các nền tảng mạng xã hội.
              </p>
              <Link href="/terms" className="inline-block text-lime hover:underline pt-1">
                Xem điều khoản dịch vụ &rarr;
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* 9. FINAL CTA SECTION */}
      <section className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="relative rounded-[32px] bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-evergreen-light/40 via-evergreen to-evergreen-dark border border-lime/30 p-8 sm:p-14 text-center space-y-6 shadow-[0_0_60px_rgba(197,242,110,0.12)] overflow-hidden">
          {/* Top highlight shimmer line */}
          <div className="absolute top-0 inset-x-0 h-px bg-gradient-to-r from-transparent via-lime/50 to-transparent" />

          <span className="font-mono text-[10px] uppercase tracking-widest text-lime">
            [ BẮT ĐẦU ]
          </span>
          <h2 className="text-3xl sm:text-5xl font-black uppercase tracking-tight text-cream font-sans">
            Sẵn Sàng Biến Video Douyin Thành Nội Dung Tiếng Việt?
          </h2>
          <p className="mx-auto max-w-lg font-mono text-xs text-cream/70">
            Trải nghiệm ngay 1 video miễn phí trên trình duyệt hoặc tải bản Windows App để xử lý không giới hạn.
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4 pt-2">
            {isLoggedIn ? (
              <Link
                href="/dich-le"
                className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-8 py-3.5 font-mono text-xs font-bold uppercase tracking-wider glow-lime glow-lime-hover shadow-xl transition-all"
              >
                <span>Vào Tool Workspace</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <button
                onClick={() => openAuthModal("register")}
                className="inline-flex items-center gap-2 rounded-full bg-lime hover:bg-lime-hover text-background px-8 py-3.5 font-mono text-xs font-bold uppercase tracking-wider glow-lime glow-lime-hover shadow-xl transition-all"
              >
                <span>Dùng Thử 1 Video Miễn Phí</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            )}
            <a
              href={getDownloadUrl()}
              className="inline-flex items-center gap-2 rounded-full glow-dark-btn px-8 py-3.5 font-mono text-xs font-bold uppercase tracking-wider text-cream transition-all"
            >
              <Download className="h-4 w-4 text-lime" />
              <span>Tải App Windows</span>
            </a>
          </div>
        </div>
      </section>
    </div>
  );
}
