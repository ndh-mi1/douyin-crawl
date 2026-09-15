import React from "react";
import Link from "next/link";
import { ArrowLeft, Lock } from "lucide-react";

export default function PrivacyPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8 py-12 space-y-10">
      <div className="space-y-4 border-b border-line pb-8">
        <Link
          href="/"
          className="inline-flex items-center gap-2 font-mono text-xs text-muted hover:text-cream transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Quay lại trang chủ</span>
        </Link>
        <div className="flex items-center gap-3">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-evergreen border border-lime/30 text-lime">
            <Lock className="h-4 w-4" />
          </span>
          <h1 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream font-sans">
            Chính Sách Bảo Mật (Privacy Policy)
          </h1>
        </div>
        <p className="font-mono text-xs text-muted">
          Cập nhật lần cuối: Ngày 07 tháng 09 năm 2026 &middot; Tuân thủ an toàn thông tin
        </p>
      </div>

      <div className="space-y-8 text-sm text-cream/90 leading-relaxed font-sans">
        {/* Mục 1 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            1. Dữ Liệu Thu Thập
          </h2>
          <p className="text-muted leading-relaxed">
            Chúng tôi tôn trọng tối đa quyền riêng tư của bạn và chỉ thu thập lượng thông tin tối thiểu cần thiết để vận hành dịch vụ:
          </p>
          <ul className="list-disc list-inside space-y-2 text-muted">
            <li><strong className="text-cream">Thông tin tài khoản:</strong> Địa chỉ Email và Mật khẩu (đã mã hóa an toàn qua thuật toán Salted SHA-256).</li>
            <li><strong className="text-cream">Thông tin giao dịch:</strong> Mã đơn hàng, thời gian thanh toán và số tiền qua cổng PayOS nhằm ghi nhận credit chính xác.</li>
            <li><strong className="text-cream">Dữ liệu xử lý kỹ thuật:</strong> URL video Douyin do người dùng gửi vào hàng đợi xử lý.</li>
          </ul>
        </section>

        {/* Mục 2 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            2. Chính Sách Tự Động Xóa Dữ Liệu Sau 24 Giờ (TTL 24H)
          </h2>
          <p className="text-muted leading-relaxed">
            Nhằm đảm bảo an toàn dung lượng và bảo mật nội dung của khách hàng:
          </p>
          <div className="bento-tile text-xs text-cream space-y-2 font-mono">
            <div>&bull; Toàn bộ video tải về, âm thanh tách giọng, file phụ đề và video thành phẩm trên máy chủ Web sẽ <strong className="text-lime">tự động bị xóa sạch vĩnh viễn sau 24 giờ</strong> kể từ lúc hoàn thành.</div>
            <div>&bull; Người dùng cần tải video về máy tính cá nhân ngay khi hệ thống hoàn tất quá trình render.</div>
          </div>
        </section>

        {/* Mục 3 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            3. Chia Sẻ Thông Tin Với Bên Thứ Ba
          </h2>
          <p className="text-muted leading-relaxed">
            douyintrans cam kết <strong className="text-cream">KHÔNG BÁN</strong>, không trao đổi hoặc chia sẻ thông tin cá nhân của người dùng cho bất kỳ tổ chức quảng cáo nào. Thông tin thanh toán chỉ được truyền tải qua cổng bảo mật HTTPS trực tiếp tới đối tác cổng thanh toán PayOS (được cấp phép bởi Ngân hàng Nhà nước) theo chuẩn bảo mật tài chính.
          </p>
        </section>

        {/* Mục 4 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            4. Bảo Mật Cho Bản Ứng Dụng Windows (Desktop App)
          </h2>
          <p className="text-muted leading-relaxed">
            Phiên bản ứng dụng cài đặt trên Windows xử lý hoàn toàn tại máy tính cá nhân của người dùng (Offline/Local Execution). Khóa API Gemini và Cookie Douyin của bạn được lưu cục bộ trong máy của bạn, không bao giờ bị gửi về máy chủ của chúng tôi.
          </p>
        </section>
      </div>
    </div>
  );
}
