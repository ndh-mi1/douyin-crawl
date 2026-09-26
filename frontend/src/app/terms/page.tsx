import React from "react";
import Link from "next/link";
import { ArrowLeft, FileText } from "lucide-react";

export default function TermsPage() {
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
            <FileText className="h-4 w-4" />
          </span>
          <h1 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-cream font-sans">
            Điều Khoản Dịch Vụ (Terms of Service)
          </h1>
        </div>
        <p className="font-mono text-xs text-muted">
          Cập nhật lần cuối: Ngày 07 tháng 09 năm 2026 &middot; Phiên bản 2.0
        </p>
      </div>

      <div className="space-y-8 text-sm text-cream/90 leading-relaxed font-sans">
        {/* Mục 1 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            1. Phạm Vi Dịch Vụ & Bản Quyền Nội Dung (Copyright & DMCA)
          </h2>
          <p className="text-muted leading-relaxed">
            douyintrans cung cấp giải pháp công nghệ hỗ trợ tự động bóc tách âm thanh, dịch thuật và lồng tiếng video ngắn từ nền tảng Douyin cho mục đích học tập, nghiên cứu và sáng tạo nội dung cá nhân.
          </p>
          <div className="rounded-xl bg-error-muted border border-error-border p-4 text-xs text-error-text space-y-1 font-mono">
            <div className="font-bold uppercase tracking-wider">[TUYÊN BỐ MIỄN TRỪ TRÁCH NHIỆM BẢN QUYỀN]</div>
            <div>
              Người dùng tự chịu 100% trách nhiệm pháp lý, bản quyền tác giả và quyền sở hữu trí tuệ đối với các video tải về, xử lý hoặc tái phân phối trên các mạng xã hội (Facebook Reels, TikTok, YouTube Shorts). douyintrans không sở hữu, không lưu trữ vĩnh viễn và không chịu trách nhiệm về bất kỳ tranh chấp bản quyền nào phát sinh từ phía bên thứ ba.
            </div>
          </div>
        </section>

        {/* Mục 2 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            2. Quy Định Về Tài Khoản & Credit
          </h2>
          <ul className="list-disc list-inside space-y-2 text-muted">
            <li>Mỗi tài khoản mới khi đăng ký hợp lệ được tặng <strong>10 phút</strong> miễn phí (1 credit = 1 phút video nguồn, làm tròn lên tối thiểu 1 phút).</li>
            <li>Phút mua qua cổng thanh toán PayOS (VietQR) có giá trị sử dụng vĩnh viễn cho đến khi dùng hết. Xử lý video chỉ chạy trên Windows App trên máy khách.</li>
            <li>Credits không có giá trị quy đổi ngược lại thành tiền mặt và không hỗ trợ chuyển nhượng giữa các tài khoản khác nhau.</li>
            <li>Hệ thống chỉ khấu trừ 01 credit sau khi video hoàn thành toàn bộ các công đoạn (ASR, Dịch, TTS, Render) và sẵn sàng tải về.</li>
          </ul>
        </section>

        {/* Mục 3 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            3. Quy Định Sử Dụng Công Bằng & An Ninh Hệ Thống
          </h2>
          <p className="text-muted leading-relaxed">
            Nghiêm cấm người dùng thực hiện các hành vi sau:
          </p>
          <ul className="list-disc list-inside space-y-2 text-muted">
            <li>Tấn công từ chối dịch vụ (DDoS), spam liên tục các yêu cầu tạo đơn hàng ảo hoặc can thiệp trái phép vào API hệ thống.</li>
            <li>Dịch các video có nội dung vi phạm thuần phong mỹ tục, pháp luật Việt Nam hoặc kích động thù địch, bạo lực.</li>
            <li>Cố ý phân tích ngược mã nguồn máy chủ (Reverse Engineering) hoặc khai thác lỗ hổng bảo mật.</li>
          </ul>
        </section>

        {/* Mục 4 */}
        <section className="space-y-3 rounded-2xl bg-card border border-line p-6">
          <h2 className="text-base font-bold uppercase tracking-wider text-lime font-mono">
            4. Giới Hạn Trách Nhiệm & Thay Đổi Điều Khoản
          </h2>
          <p className="text-muted leading-relaxed">
            Chúng tôi có quyền cập nhật, bổ sung các điều khoản này theo yêu cầu pháp lý và vận hành kỹ thuật. Các thay đổi sẽ có hiệu lực ngay khi được đăng tải công khai trên website.
          </p>
        </section>
      </div>
    </div>
  );
}
