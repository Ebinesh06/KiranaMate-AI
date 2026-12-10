
import { NavLink } from "react-router-dom";
import {
  LayoutDashboard,
  Package,
  ShoppingCart,
  Users,
  ChartNoAxesCombined,
  Truck,
  Settings,
  LogOut,
  X,
  Bot,
  Bell,
  Mail,
} from "lucide-react";

const navigation = [
  { name: "Overview", path: "/shopkeeper", icon: LayoutDashboard },
  { name: "Inventory", path: "/shopkeeper/inventory", icon: Package },
  { name: "Orders", path: "/shopkeeper/orders", icon: ShoppingCart },
  { name: "Customers", path: "/shopkeeper/customers", icon: Users },
  { name: "Insights", path: "/shopkeeper/insights", icon: ChartNoAxesCombined },
  { name: "Suppliers", path: "/shopkeeper/suppliers", icon: Truck },
  { name: "NEARLY AI", path: "/shopkeeper/ai", icon: Bot },
  { name: "Updates", path: "/shopkeeper/updates", icon: Bell },
  { name: "Mail Drafter", path: "/shopkeeper/mail-drafter", icon: Mail },
];

export default function Sidebar({ open, onClose }) {
  return (
    <>
      {open && (
        <button
          className="fixed inset-0 z-40 bg-black/40 lg:hidden"
          onClick={onClose}
          aria-label="Close navigation"
        />
      )}

      <aside className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-[#E5DFD2] bg-[#F4F0E6] transition-transform duration-300 lg:translate-x-0 ${
        open ? "translate-x-0" : "-translate-x-full"
      }`}>
        <div className="flex h-20 items-center justify-between border-b border-[#E5DFD2] px-6">
          <div>
            <h1 className="font-serif text-2xl font-bold text-[#2C361D]">
              NEARLY<span className="text-[#965132]">.</span>
            </h1>
            <p className="mt-0.5 text-[9px] tracking-[0.2em] text-[#97916D]">
              SHOPKEEPER PANEL
            </p>
          </div>
          <button onClick={onClose} className="p-2 lg:hidden" aria-label="Close sidebar">
            <X size={20} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-6">
          <p className="mb-3 px-3 text-[10px] font-semibold uppercase tracking-widest text-[#97916D]">
            Workspace
          </p>

          <nav className="space-y-1">
            {navigation.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  end={item.path === "/shopkeeper"}
                  onClick={onClose}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-xl px-3 py-3 text-sm transition ${
                      isActive
                        ? "bg-[#2C361D] font-semibold text-[#F4F0E6]"
                        : "text-[#666657] hover:bg-[#EAE5D9]"
                    }`
                  }
                >
                  <Icon size={18} />
                  {item.name}
                </NavLink>
              );
            })}
          </nav>
        </div>

        <div className="border-t border-[#E5DFD2] p-5">
          <button className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm text-[#666657] hover:bg-[#EAE5D9]">
            <Settings size={18} /> Settings
          </button>
          <NavLink to="/" className="mt-1 flex items-center gap-3 rounded-xl px-3 py-3 text-sm text-[#965132] hover:bg-[#EAE5D9]">
            <LogOut size={18} /> Back to storefront
          </NavLink>
        </div>
      </aside>
    </>
  );
}
