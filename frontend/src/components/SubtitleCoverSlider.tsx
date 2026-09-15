"use client";

import React, { useState } from "react";
import { Sliders, Monitor, ChevronDown } from "lucide-react";

interface SubtitleCoverSliderProps {
  coverTop: number;
  coverBottom: number;
  onChange: (top: number, bottom: number) => void;
  videoPreviewUrl?: string;
}

export default function SubtitleCoverSlider({
  coverTop,
  coverBottom,
  onChange,
  videoPreviewUrl,
}: SubtitleCoverSliderProps) {
  const [showCustomSliders, setShowCustomSliders] = useState(false);

  const handleTopChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = parseFloat(e.target.value);
    if (val < coverBottom) {
      onChange(val, coverBottom);
    }
  };

  const handleBottomChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = parseFloat(e.target.value);
    if (val > coverTop) {
      onChange(coverTop, val);
    }
  };

  const topPercent = Math.round(coverTop * 100);
  const bottomPercent = Math.round(coverBottom * 100);
  const heightPercent = Math.max(0, bottomPercent - topPercent);

  const presets = [
    { label: "Tự động (Chuẩn)", top: 0.75, bottom: 0.95 },
    { label: "Hẹp (Sub nhỏ)", top: 0.80, bottom: 0.96 },
    { label: "Rộng (Sub 2 dòng)", top: 0.70, bottom: 0.95 },
  ];

  const activePreset = presets.find(
    (p) => Math.abs(p.top - coverTop) < 0.02 && Math.abs(p.bottom - coverBottom) < 0.02
  );

  return (
    <div className="rounded-2xl bg-card border border-line p-5 space-y-5">
      <div className="flex items-center justify-between border-b border-line/60 pb-3">
        <div className="flex items-center gap-2">
          <Sliders className="h-4 w-4 text-lime" />
          <h4 className="font-mono text-xs uppercase tracking-wider text-cream font-bold">
            Vùng Che Phụ Đề Gốc
          </h4>
        </div>
        <span className="font-mono text-[10px] text-lime bg-lime/10 border border-lime/20 px-2.5 py-0.5 rounded-full font-semibold">
          {activePreset ? activePreset.label : "Tùy chỉnh"}
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
        {/* 9:16 Aspect Ratio Frame */}
        <div className="md:col-span-5 flex flex-col items-center justify-center">
          <div className="relative w-36 h-64 rounded-2xl overflow-hidden border border-line bg-background shadow-inner flex flex-col justify-between">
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

            {/* Top guide area */}
            <div
              style={{ height: `${topPercent}%` }}
              className="w-full bg-transparent border-b border-line/30 relative"
            />

            {/* Active Mask Area */}
            <div
              style={{
                top: `${topPercent}%`,
                height: `${heightPercent}%`,
              }}
              className="absolute left-0 right-0 bg-lime/25 border-y border-lime/80 backdrop-blur-sm flex items-center justify-center transition-all"
            >
              <div className="bg-background/90 px-2 py-0.5 rounded font-mono text-[8px] font-bold text-lime tracking-wider uppercase border border-lime/30">
                DẢI MỜ CHE SUB
              </div>
            </div>

            {/* Bottom guide area */}
            <div
              style={{ height: `${100 - bottomPercent}%` }}
              className="w-full bg-transparent border-t border-line/30 relative"
            />
          </div>
          <span className="font-mono text-[10px] text-muted tracking-wider mt-2">
            Mô phỏng vùng mờ 9:16
          </span>
        </div>

        {/* Presets & Optional Sliders */}
        <div className="md:col-span-7 space-y-4">
          <div className="space-y-2">
            <span className="font-mono text-[10px] uppercase tracking-wider text-muted block">
              CHỌN MỨC ĐỘ CHE SUB:
            </span>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {presets.map((preset) => {
                const isActive =
                  Math.abs(preset.top - coverTop) < 0.02 &&
                  Math.abs(preset.bottom - coverBottom) < 0.02;
                return (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => {
                      onChange(preset.top, preset.bottom);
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

          {/* Toggle Custom Sliders */}
          <div className="pt-2">
            <button
              type="button"
              onClick={() => setShowCustomSliders(!showCustomSliders)}
              className="inline-flex items-center gap-1.5 font-mono text-xs text-muted hover:text-cream transition-colors"
            >
              <Sliders className="h-3.5 w-3.5 text-lime" />
              <span>{showCustomSliders ? "Thu gọn thanh trượt" : "Tùy chỉnh vị trí thanh trượt"}</span>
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
                  <span className="text-muted">Mép trên vùng che</span>
                  <span className="text-lime font-bold">{topPercent}%</span>
                </div>
                <input
                  type="range"
                  min="0.5"
                  max="0.95"
                  step="0.01"
                  value={coverTop}
                  onChange={handleTopChange}
                  className="w-full h-1.5 bg-evergreen rounded-lg appearance-none cursor-pointer accent-lime"
                />
              </div>

              <div>
                <div className="flex justify-between font-mono text-[11px] mb-1.5">
                  <span className="text-muted">Mép dưới vùng che</span>
                  <span className="text-lime font-bold">{bottomPercent}%</span>
                </div>
                <input
                  type="range"
                  min="0.6"
                  max="1.0"
                  step="0.01"
                  value={coverBottom}
                  onChange={handleBottomChange}
                  className="w-full h-1.5 bg-evergreen rounded-lg appearance-none cursor-pointer accent-lime"
                />
              </div>

              <div className="text-[10px] font-mono text-muted/60 pt-1">
                cover_top: {coverTop.toFixed(2)} &middot; cover_bottom: {coverBottom.toFixed(2)}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
