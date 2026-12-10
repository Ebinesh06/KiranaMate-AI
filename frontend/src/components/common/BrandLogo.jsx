
export default function BrandLogo({ showTagline = false, compact = false }) {
  return (
    <div className="flex flex-col">
      <div className="flex items-center gap-2">
        <span
          className={`font-serif font-bold tracking-[-0.07em] text-[#2C361D] ${
            compact ? "text-2xl" : "text-3xl"
          }`}
        >
          NEARLY
        </span>

        <svg
          viewBox="0 0 44 44"
          className={compact ? "w-7 h-7" : "w-9 h-9"}
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <path
            d="M5 21L22 7L39 21"
            stroke="#965132"
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M11 19V36H33V19"
            stroke="#2C361D"
            strokeWidth="2.3"
            strokeLinecap="round"
          />
          <path
            d="M22 35V27"
            stroke="#2C361D"
            strokeWidth="2"
          />
          <path
            d="M22 28C15 28 15 20 15 20C22 20 25 24 22 28Z"
            fill="#97916D"
          />
          <path
            d="M22 28C22 21 29 19 29 19C30 26 26 29 22 28Z"
            fill="#97916D"
          />
        </svg>
      </div>

      {showTagline && (
        <span className="mt-1 text-[10px] font-medium tracking-wider text-[#97916D]">
          GOOD THINGS, CLOSER TO HOME.
        </span>
      )}
    </div>
  );
}
