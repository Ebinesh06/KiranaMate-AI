
export default function StatCard({
  title,
  value,
  change,
  description,
  icon: Icon,
  positive = true,
}) {
  return (
    <article className="rounded-2xl border border-[#E5DFD2] bg-[#FAF8F2] p-5 transition hover:-translate-y-1 hover:shadow-md">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium text-[#777568]">{title}</p>
          <h3 className="mt-3 font-serif text-3xl font-semibold text-[#2C361D]">
            {value}
          </h3>
        </div>

        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#EAE5D9] text-[#2C361D]">
          {Icon && <Icon size={21} strokeWidth={1.7} />}
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <span
          className={`text-xs font-semibold ${
            positive ? "text-[#557342]" : "text-[#965132]"
          }`}
        >
          {change}
        </span>
        <span className="text-[11px] text-[#97916D]">
          {description}
        </span>
      </div>
    </article>
  );
}
