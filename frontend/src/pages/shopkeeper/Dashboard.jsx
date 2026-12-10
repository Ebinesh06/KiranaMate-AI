
import { useEffect, useState } from "react";
import {
  IndianRupee,
  ShoppingBag,
  Users,
  Package,
  ArrowUpRight,
  Clock3,
  AlertTriangle,
  ArrowRight,
  Plus,
} from "lucide-react";

import Sidebar from "../../components/shopkeeper/Sidebar.jsx";
import DashboardHeader from "../../components/shopkeeper/DashboardHeader.jsx";
import StatCard from "../../components/shopkeeper/StatCard.jsx";
import { apiRequest } from "../../api.js";

const stats = [
  {
    title: "Today's Revenue",
    value: "₹12,450",
    change: "+12.8%",
    description: "compared to yesterday",
    icon: IndianRupee,
    positive: true,
  },
  {
    title: "Total Orders",
    value: "86",
    change: "+8.2%",
    description: "compared to yesterday",
    icon: ShoppingBag,
    positive: true,
  },
  {
    title: "Total Customers",
    value: "248",
    change: "+5.4%",
    description: "this month",
    icon: Users,
    positive: true,
  },
  {
    title: "Products in Stock",
    value: "142",
    change: "8 items",
    description: "need restocking",
    icon: Package,
    positive: false,
  },
];

const weeklySales = [
  { day: "Mon", amount: 45 },
  { day: "Tue", amount: 68 },
  { day: "Wed", amount: 52 },
  { day: "Thu", amount: 85 },
  { day: "Fri", amount: 62 },
  { day: "Sat", amount: 96 },
  { day: "Sun", amount: 74 },
];

const recentOrders = [
  {
    id: "#ORD-1024",
    customer: "Rahul Sharma",
    items: "3 items",
    amount: "₹245",
    status: "Completed",
  },
  {
    id: "#ORD-1023",
    customer: "Priya Kumar",
    items: "5 items",
    amount: "₹580",
    status: "Processing",
  },
  {
    id: "#ORD-1022",
    customer: "Arjun Nair",
    items: "2 items",
    amount: "₹125",
    status: "Completed",
  },
  {
    id: "#ORD-1021",
    customer: "Sneha Rao",
    items: "4 items",
    amount: "₹390",
    status: "Pending",
  },
];

const lowStock = [
  { name: "Amul Taaza Milk", stock: 4, unit: "packs" },
  { name: "Maggi Noodles", stock: 6, unit: "packs" },
  { name: "Tata Salt", stock: 3, unit: "packs" },
];

export default function Dashboard() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [rewards, setRewards] = useState(null);
  const [rewardsLoading, setRewardsLoading] = useState(true);
  const [rewardsError, setRewardsError] = useState("");

  const maxSales = Math.max(...weeklySales.map((item) => item.amount));

  useEffect(() => {
    const controller = new AbortController();

    async function loadRewards() {
      setRewardsLoading(true);
      setRewardsError("");
      try {
        const data = await apiRequest(
          "/api/shopkeeper/rewards",
          { signal: controller.signal },
          "Could not load shopkeeper rewards."
        );
        setRewards(data);
      } catch (error) {
        if (!controller.signal.aborted) {
          setRewardsError(error.message || "Could not load shopkeeper rewards.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setRewardsLoading(false);
        }
      }
    }

    loadRewards();
    return () => controller.abort();
  }, []);

  return (
    <div className="min-h-screen bg-[#F4F0E6]">
      <Sidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="min-h-screen lg:pl-64">
        <DashboardHeader
          onMenuClick={() => setSidebarOpen(true)}
        />

        <main className="mx-auto max-w-[1600px] p-5 md:p-8">

          {/* WELCOME */}
          <section className="mb-8 flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-[#965132]">
                Wednesday, 10 December 2026
              </p>

              <h1 className="font-serif text-3xl font-semibold text-[#2C361D] md:text-4xl">
                Good morning, Shop Owner.
              </h1>

              <p className="mt-2 text-sm text-[#777568]">
                Here's what's happening with your store today.
              </p>
            </div>

            <button className="flex w-fit items-center gap-2 rounded-full bg-[#2C361D] px-5 py-3 text-xs font-semibold text-white transition hover:bg-[#965132]">
              <Plus size={16} />
              Add New Product
            </button>
          </section>

          {/* STATISTICS */}
          <p className="mb-3 text-[10px] font-semibold uppercase tracking-wider text-[#97916D]">
            Sample dashboard analytics · not live backend metrics
          </p>
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {stats.map((stat) => (
              <StatCard key={stat.title} {...stat} />
            ))}
          </section>

          <section className="mt-4 rounded-2xl border border-[#E5DFD2] bg-[#FAF8F2] p-5 md:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#965132]">
                  Live backend data
                </p>
                <h2 className="mt-1 font-serif text-xl font-semibold text-[#2C361D]">
                  Shopkeeper rewards
                </h2>
              </div>
              <p className="font-serif text-3xl font-semibold text-[#2C361D]">
                {rewardsLoading
                  ? "..."
                  : rewards?.found
                  ? rewards.business_points
                  : "—"}
              </p>
            </div>
            <p className="mt-1 text-xs text-[#97916D]">KiranaCircle business points</p>
            {rewardsError ? (
              <p role="alert" className="mt-3 text-sm text-[#965132]">
                {rewardsError}
              </p>
            ) : !rewardsLoading && rewards && !rewards.found ? (
              <p className="mt-3 text-sm text-[#777568]">
                No shopkeeper rewards account was found.
              </p>
            ) : null}
          </section>

          {/* CHART AND AI INSIGHTS */}
          <section className="mt-7 grid grid-cols-1 gap-5 xl:grid-cols-3">

            {/* SALES CHART */}
            <div className="rounded-2xl border border-[#E5DFD2] bg-[#FAF8F2] p-5 md:p-6 xl:col-span-2">

              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="font-serif text-xl font-semibold text-[#2C361D]">
                    Sales Overview
                  </h2>
                  <p className="mt-1 text-xs text-[#97916D]">
                    Sample weekly performance · demo data
                  </p>
                </div>

                <span className="rounded-full border border-[#E5DFD2] px-3 py-2 text-xs text-[#666657]">
                  This week
                </span>
              </div>

              <div className="mt-8 flex h-52 items-end justify-between gap-3 border-b border-[#E5DFD2] px-1">
                {weeklySales.map((item) => (
                  <div
                    key={item.day}
                    className="flex h-full flex-1 flex-col items-center justify-end gap-2"
                  >
                    <div
                      className="w-full max-w-10 rounded-t-lg bg-[#97916D] transition-all duration-500 hover:bg-[#965132]"
                      style={{
                        height: `${(item.amount / maxSales) * 100}%`,
                      }}
                      title={`${item.amount}% of peak daily sales`}
                    />

                    <span className="text-[10px] text-[#97916D]">
                      {item.day}
                    </span>
                  </div>
                ))}
              </div>

              <div className="mt-5 flex items-center justify-between">
                <div>
                  <p className="text-xs text-[#97916D]">
                    Weekly revenue
                  </p>
                  <p className="mt-1 font-serif text-2xl font-semibold text-[#2C361D]">
                    ₹48,290
                  </p>
                </div>

                <div className="flex items-center gap-1 text-xs font-semibold text-[#557342]">
                  <ArrowUpRight size={16} />
                  14.5%
                </div>
              </div>
            </div>

            {/* AI INSIGHTS */}
            <div className="rounded-2xl bg-[#2C361D] p-6 text-[#F4F0E6]">
              <div className="flex items-center gap-2">
                <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#465239]">
                  <Clock3 size={18} className="text-[#CDB694]" />
                </div>

                <p className="text-xs font-semibold tracking-wide text-[#CDB694]">
                  NEARLY AI INSIGHTS
                </p>
              </div>

              <h2 className="mt-6 font-serif text-2xl">
                Your store at a glance.
              </h2>

              <div className="mt-6 space-y-5">

                <div className="border-b border-white/10 pb-4">
                  <p className="text-sm font-semibold">
                    Restock reminder
                  </p>
                  <p className="mt-1 text-xs leading-5 text-[#D0CEBF]">
                    Milk and salt are running low. Consider ordering more stock.
                  </p>
                </div>

                <div className="border-b border-white/10 pb-4">
                  <p className="text-sm font-semibold">
                    Sales opportunity
                  </p>
                  <p className="mt-1 text-xs leading-5 text-[#D0CEBF]">
                    Your snack category is performing well this week.
                  </p>
                </div>

                <div>
                  <p className="text-sm font-semibold">
                    Customer activity
                  </p>
                  <p className="mt-1 text-xs leading-5 text-[#D0CEBF]">
                    Several customers have placed repeat orders this month.
                  </p>
                </div>

              </div>

              <p className="mt-6 text-[10px] text-[#CDB694]">
                DEMO INSIGHTS · SAMPLE DATA
              </p>
            </div>
          </section>

          {/* RECENT ORDERS AND LOW STOCK */}
          <section className="mt-7 grid grid-cols-1 gap-5 xl:grid-cols-3">

            {/* ORDERS */}
            <div className="overflow-hidden rounded-2xl border border-[#E5DFD2] bg-[#FAF8F2] xl:col-span-2">

              <div className="flex items-center justify-between border-b border-[#E5DFD2] p-5 md:px-6">
                <div>
                  <h2 className="font-serif text-xl font-semibold text-[#2C361D]">
                    Recent Orders
                  </h2>
                  <p className="mt-1 text-xs text-[#97916D]">
                    Sample order rows · not live customer purchases
                  </p>
                </div>

                <button className="flex items-center gap-1 text-xs font-semibold text-[#965132]">
                  View all <ArrowRight size={14} />
                </button>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full min-w-[550px] text-left">
                  <thead className="bg-[#F4F0E6] text-[10px] uppercase tracking-wider text-[#97916D]">
                    <tr>
                      <th className="px-6 py-4">Order</th>
                      <th className="px-6 py-4">Customer</th>
                      <th className="px-6 py-4">Items</th>
                      <th className="px-6 py-4">Amount</th>
                      <th className="px-6 py-4">Status</th>
                    </tr>
                  </thead>

                  <tbody className="divide-y divide-[#E5DFD2]">
                    {recentOrders.map((order) => (
                      <tr key={order.id} className="text-xs">
                        <td className="px-6 py-4 font-semibold text-[#2C361D]">
                          {order.id}
                        </td>

                        <td className="px-6 py-4 text-[#666657]">
                          {order.customer}
                        </td>

                        <td className="px-6 py-4 text-[#666657]">
                          {order.items}
                        </td>

                        <td className="px-6 py-4 font-semibold text-[#2C361D]">
                          {order.amount}
                        </td>

                        <td className="px-6 py-4">
                          <span
                            className={`rounded-full px-2.5 py-1 text-[10px] font-semibold ${
                              order.status === "Completed"
                                ? "bg-[#E4EBDD] text-[#557342]"
                                : order.status === "Processing"
                                ? "bg-[#F2E8D5] text-[#946C2F]"
                                : "bg-[#F0E1D9] text-[#965132]"
                            }`}
                          >
                            {order.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* LOW STOCK */}
            <div className="rounded-2xl border border-[#E5DFD2] bg-[#FAF8F2] p-5 md:p-6">

              <div className="flex items-center gap-2">
                <AlertTriangle size={19} className="text-[#965132]" />

                <h2 className="font-serif text-xl font-semibold text-[#2C361D]">
                  Low Stock Alerts
                </h2>
              </div>

              <p className="mt-2 text-xs text-[#97916D]">
                Sample low-stock list · not live inventory
              </p>

              <div className="mt-5 space-y-4">
                {lowStock.map((item) => (
                  <div
                    key={item.name}
                    className="flex items-center justify-between gap-3 border-b border-[#E5DFD2] pb-4 last:border-0"
                  >
                    <div>
                      <p className="text-sm font-semibold text-[#2C361D]">
                        {item.name}
                      </p>

                      <p className="mt-1 text-[11px] text-[#97916D]">
                        Remaining stock
                      </p>
                    </div>

                    <div className="text-right">
                      <p className="font-serif text-xl font-semibold text-[#965132]">
                        {item.stock}
                      </p>

                      <p className="text-[10px] text-[#97916D]">
                        {item.unit}
                      </p>
                    </div>
                  </div>
                ))}
              </div>

              <button className="mt-2 flex w-full items-center justify-center gap-2 rounded-full border border-[#D8D0C0] py-3 text-xs font-semibold text-[#2C361D] transition hover:bg-[#EAE5D9]">
                Manage inventory <ArrowRight size={14} />
              </button>
            </div>
          </section>

          <footer className="py-8 text-center text-[10px] text-[#97916D]">
            NEARLY SHOPKEEPER PANEL · DEMO VERSION
          </footer>

        </main>
      </div>
    </div>
  );
}
