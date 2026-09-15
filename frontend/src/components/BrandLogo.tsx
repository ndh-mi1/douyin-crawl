import React from "react";

interface BrandLogoProps {
  className?: string;
  size?: "sm" | "md" | "lg" | "xl";
  showWordmark?: boolean;
  showVersion?: boolean;
}

export default function BrandLogo({
  className = "",
  size = "md",
  showWordmark = true,
  showVersion = true,
}: BrandLogoProps) {
  // Dimensions map
  const dimensions = {
    sm: { box: "h-7 w-7", text: "text-sm", ver: "text-[8px]" },
    md: { box: "h-8 w-8", text: "text-base", ver: "text-[9px]" },
    lg: { box: "h-10 w-10", text: "text-lg", ver: "text-[10px]" },
    xl: { box: "h-12 w-12", text: "text-xl", ver: "text-[11px]" },
  };

  const dim = dimensions[size];

  return (
    <div className={`flex items-center gap-2.5 ${className}`}>
      {/* Icon Mark */}
      <div
        className={`relative flex ${dim.box} shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-evergreen via-[#132c25] to-[#0d1e19] border border-lime/30 shadow-[0_0_12px_rgba(197,242,110,0.18)] transition-all duration-300 hover:border-lime hover:shadow-[0_0_16px_rgba(197,242,110,0.35)] overflow-hidden`}
      >
        {/* Subtle inner radial sheen */}
        <div className="absolute inset-0 bg-radial-gradient from-lime/10 to-transparent pointer-events-none" />

        <svg
          viewBox="0 0 40 40"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="h-[72%] w-[72%] drop-shadow-[0_1px_4px_rgba(0,0,0,0.5)]"
        >
          {/* Soundwave input pillar (Muted cream) */}
          <rect
            x="8"
            y="14"
            width="3.5"
            height="12"
            rx="1.75"
            fill="#8D918D"
            fillOpacity="0.85"
          />
          {/* High-frequency peak pillar (Electric Lime) */}
          <rect
            x="14"
            y="9"
            width="3.5"
            height="22"
            rx="1.75"
            fill="#C5F26E"
          />
          {/* Translation video playhead (Forward Chevron with smooth tip) */}
          <path
            d="M21 11.8C21 10.5 22.4 9.7 23.5 10.4L32.2 18.6C33.2 19.3 33.2 20.7 32.2 21.4L23.5 29.6C22.4 30.3 21 29.5 21 28.2V11.8Z"
            fill="url(#limeGradient)"
          />
          {/* Defs for subtle high-tech gradient */}
          <defs>
            <linearGradient
              id="limeGradient"
              x1="21"
              y1="10"
              x2="33"
              y2="30"
              gradientUnits="userSpaceOnUse"
            >
              <stop stopColor="#D9F99D" />
              <stop offset="1" stopColor="#A3E635" />
            </linearGradient>
          </defs>
        </svg>
      </div>

      {/* Wordmark */}
      {showWordmark && (
        <div className="flex flex-col leading-none">
          <span
            className={`font-black tracking-tight text-cream font-sans ${dim.text} lowercase select-none`}
          >
            douyin<span className="text-lime">trans</span>
          </span>
          {showVersion && (
            <span
              className={`font-mono ${dim.ver} tracking-widest text-muted uppercase font-medium pt-0.5 select-none`}
            >
              Pipeline v2.0
            </span>
          )}
        </div>
      )}
    </div>
  );
}
