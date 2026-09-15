"use client";

import React, { useState } from "react";
import { Move, Monitor, Sliders, ChevronDown } from "lucide-react";

interface BadgePositionSliderProps {
  badgeY: number; // 0.02 to 0.90 (fraction of video height, default 0.065 = 6.5%)
  badgeX: number; // 0.0 to 1.0 (0.5 = center, 0.05 = left, 0.95 = right)
  onChangeY: (y: number) => void;
  onChangeX: (x: number) => void;
  videoPreviewUrl?: string;
  channelName?: string;
  avatarPreviewUrl?: string;
}

export default function BadgePositionSlider({
  badgeY,
  badgeX,
  onChangeY,
  onChangeX,
  videoPreviewUrl,
  channelName,
  avatarPreviewUrl,
}: BadgePositionSliderProps) {
  const [showCustomSliders, setShowCustomSliders] = useState(false);

  const yPercent = Math.round(badgeY * 100);
  const xPercent = Math.round(badgeX * 100);

  const presets = [
    { label: "Trên giữa (Chuẩn)", y: 0.065, x: 0.5 },
    { label: "Trên trái", y: 0.065, x: 0.18 },
    { label: "Trên phải", y: 0.065, x: 0.82 },
    { label: "Chính giữa", y: 0.45, x: 0.5 },
    { label: "Phía dưới", y: 0.82, x: 0.5 },
  ];

  const activePreset = presets.find(
    (p) => Math.abs(p.y - badgeY) < 0.02 && Math.abs(p.x - badgeX) < 0.03
  );

  return (
    <div className="rounded-2xl bg-card border border-line p-5 space-y-5">
      <div className="flex items-center justify-between border-b border-line/60 pb-3">
        <div className="flex items-center gap-2">
          <Move className="h-4 w-4 text-lime" />
          <h4 className="font-mono text-xs uppercase tracking-wider text-cream font-bold">
            Vị Trí Huy Hiệu Kênh
          </h4>
        </div>
        <span className="font-mono text-[10px] text-lime bg-lime/10 border border-lime/20 px-2.5 py-0.5 rounded-full font-semibold">
          {activePreset ? activePreset.label : "Tùy chỉnh"}
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
        {/* 9:16 Visual Canvas with Realtime Interactive Badge */}
        <div className="md:col-span-5 flex flex-col items-center justify-center">
          <div className="relative w-36 h-64 rounded-2xl overflow-hidden border border-line bg-background shadow-inner">
            {videoPreviewUrl ? (
              <video
                src={videoPreviewUrl}
                className="absolute inset-0 h-full w-full object-cover opacity-60 pointer-events-none"
              />
            ) : (
              <div className="absolute inset-0 flex flex-col items-center justify-center text-muted-dark pointer-events-none p-4 text-center">
                <Monitor className="h-6 w-6 mb-2 opacity-40 text-muted" />
                <span className="font-mono text-[9px] uppercase tracking-widest text-muted">
                  9:16 PREVIEW
                </span>
              </div>
            )}

            {/* Safe zone subtle dashed indicators */}
            <div className="absolute top-[5%] left-0 right-0 border-b border-dashed border-white/10 pointer-events-none" />
            <div className="absolute bottom-[20%] left-0 right-0 border-t border-dashed border-white/10 pointer-events-none" />

            {/* Realtime Interactive Badge on Canvas */}
            <div
              style={{
                top: `${yPercent}%`,
                left: `${xPercent}%`,
                transform: "translate(-50%, 0)",
              }}
              className="absolute max-w-[85%] inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-[#0C120F]/90 border border-white/20 shadow-xl transition-all pointer-events-none select-none z-10"
            >
              {avatarPreviewUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={avatarPreviewUrl}
                  alt="Badge"
                  className="h-3.5 w-3.5 rounded-full object-cover border border-white/40 flex-shrink-0"
                />
              ) : (
                <div className="h-3.5 w-3.5 rounded-full bg-lime/30 border border-lime flex items-center justify-center text-[7px] font-bold text-lime flex-shrink-0">
                  {channelName ? channelName.charAt(0).toUpperCase() : "C"}
                </div>
              )}
              <span className="text-[9px] font-sans font-bold text-cream truncate max-w-[70px]">
                {channelName?.trim() || "Tên Kênh"}
              </span>
            </div>
          </div>
          <span className="font-mono text-[10px] text-muted tracking-wider mt-2">
            Mô phỏng vị trí 9:16
          </span>
        </div>

        {/* Presets & Optional Custom Sliders */}
        <div className="md:col-span-7 space-y-4">
          <div className="space-y-2">
            <span className="font-mono text-[10px] uppercase tracking-wider text-muted block">
              CHỌN VỊ TRÍ NHANH:
            </span>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {presets.map((preset) => {
                const isActive =
                  Math.abs(preset.y - badgeY) < 0.02 && Math.abs(preset.x - badgeX) < 0.03;
                return (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => {
                      onChangeY(preset.y);
                      onChangeX(preset.x);
                    }}
                    className={`rounded-xl border px-3 py-2 text-xs font-mono text-center transition-all ${
                      isActive
                        ? "bg-evergreen text-lime border-lime/50 font-bold shadow-[0_0_10px_rgba(197,242,110,0.15)]"
                        : "bg-background/80 hover:bg-evergreen-dark border-line text-muted hover:text-cream"
                    }`}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Toggle Custom Position Button */}
          <div className="pt-2">
            <button
              type="button"
              onClick={() => setShowCustomSliders(!showCustomSliders)}
              className="inline-flex items-center gap-1.5 font-mono text-xs text-muted hover:text-cream transition-colors"
            >
              <Sliders className="h-3.5 w-3.5 text-lime" />
              <span>{showCustomSliders ? "Thu gọn tùy chỉnh vị trí" : "Tùy chỉnh vị trí chi tiết"}</span>
              <ChevronDown
                className={`h-3.5 w-3.5 transition-transform duration-200 ${
                  showCustomSliders ? "rotate-180" : ""
                }`}
              />
            </button>
          </div>

          {/* Collapsible Sliders */}
          {showCustomSliders && (
            <div className="p-3.5 rounded-2xl bg-background/60 border border-line space-y-4 pt-4">
              <div>
                <div className="flex justify-between font-mono text-[11px] mb-1.5">
                  <span className="text-muted">Chiều dọc (Cao / Thấp)</span>
                  <span className="text-lime font-bold">{yPercent}%</span>
                </div>
                <input
                  type="range"
                  min="0.03"
                  max="0.85"
                  step="0.005"
                  value={badgeY}
                  onChange={(e) => onChangeY(parseFloat(e.target.value))}
                  className="w-full h-1.5 bg-evergreen rounded-lg appearance-none cursor-pointer accent-lime"
                />
              </div>

              <div>
                <div className="flex justify-between font-mono text-[11px] mb-1.5">
                  <span className="text-muted">Chiều ngang (Trái / Phải)</span>
                  <span className="text-lime font-bold">{xPercent}%</span>
                </div>
                <input
                  type="range"
                  min="0.10"
                  max="0.90"
                  step="0.01"
                  value={badgeX}
                  onChange={(e) => onChangeX(parseFloat(e.target.value))}
                  className="w-full h-1.5 bg-evergreen rounded-lg appearance-none cursor-pointer accent-lime"
                />
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
