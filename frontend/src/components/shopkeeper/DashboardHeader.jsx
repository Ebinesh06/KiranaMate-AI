
import { Menu, Bell, Search, ChevronDown } from "lucide-react";

export default function DashboardHeader({ onMenuClick }) {
  return (
    <header className="sticky top-0 z-30 flex h-20 items-center justify-between border-b border-[#E5DFD2] bg-[#FAF8F2]/95 px-5 backdrop-blur md:px-8">

      <div className="flex items-center gap-3">
        <button
          onClick={onMenuClick}
          className="rounded-lg p-2 text-[#2C361D] hover:bg-[#EAE5D9] lg:hidden"
          aria-label="Open navigation"
        >
          <Menu size={22} />
        </button>

        <div>
          <p className="text-xs text-[#97916D]">Workspace / Overview</p>
          <h2 className="font-serif text-xl font-semibold text-[#2C361D]">
            Dashboard
          </h2>
        </div>
      </div>

      <div className="flex items-center gap-3 md:gap-5">
        <div className="hidden items-center gap-2 rounded-full border border-[#E5DFD2] bg-white px-3 py-2 md:flex">
          <Search size={15} className="text-[#97916D]" />
          <input
            placeholder="Search..."
            className="w-32 bg-transparent text-xs outline-none"
          />
        </div>

        <button
          className="relative rounded-full p-2 text-[#2C361D] hover:bg-[#EAE5D9]"
          aria-label="Notifications"
        >
          <Bell size={19} />
          <span className="absolute right-2 top-2 h-2 w-2 rounded-full bg-[#965132]" />
        </button>

        <div className="flex items-center gap-2 border-l border-[#E5DFD2] pl-3 md:pl-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#2C361D] text-sm font-semibold text-white">
            S
          </div>

          <div className="hidden sm:block">
            <p className="text-xs font-semibold text-[#2C361D]">
              Shop Owner
            </p>
            <p className="text-[10px] text-[#97916D]">
              Store Administrator
            </p>
          </div>

          <ChevronDown size={15} className="hidden text-[#97916D] sm:block" />
        </div>
      </div>
    </header>
  );
}
