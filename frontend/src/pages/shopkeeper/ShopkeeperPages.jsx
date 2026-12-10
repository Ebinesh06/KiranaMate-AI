
import { useEffect, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";

import {
  Package,
  ShoppingCart,
  Users,
  Truck,
  Bot,
  Mail,
  Plus,
  Search,
  Send,
  Sparkles,
  AlertTriangle,
  CheckCircle,
  Clock,
  Trash2,
  ArrowUpRight,
  ClipboardList,
} from "lucide-react";

import { apiRequest } from "../../api.js";
import Sidebar from "../../components/shopkeeper/Sidebar.jsx";
import DashboardHeader from "../../components/shopkeeper/DashboardHeader.jsx";

// --------------------------------------------------
// INITIAL DATA
// --------------------------------------------------

const initialSuppliers = [
  {
    id: 1,
    name: "Fresh Dairy Distributors",
    category: "Dairy",
    contact: "98765 43210",
    email: "dairy@example.com",
    status: "Active",
  },
  {
    id: 2,
    name: "City Wholesale Mart",
    category: "Groceries",
    contact: "98765 12345",
    email: "wholesale@example.com",
    status: "Active",
  },
  {
    id: 3,
    name: "Metro Food Supplies",
    category: "Snacks",
    contact: "99887 76655",
    email: "metro@example.com",
    status: "Active",
  },
];

function mapShopkeeperProduct(product) {
  return {
    ...product,
    price: Number(product.price),
    stock: Number(product.stock),
    supplier:
      product.category === "Dairy"
        ? "Fresh Dairy Distributors"
        : product.category === "Snacks"
        ? "Metro Food Supplies"
        : "City Wholesale Mart",
    minimumStock: 20,
    localDemo: false,
  };
}

// --------------------------------------------------
// COMMON LAYOUT
// --------------------------------------------------

function Shell({ children, title, subtitle }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[#F4F0E6]">
      <Sidebar open={open} onClose={() => setOpen(false)} />

      <div className="min-h-screen lg:pl-64">
        <DashboardHeader onMenuClick={() => setOpen(true)} />

        <main className="mx-auto max-w-[1500px] p-5 md:p-8">
          <div className="mb-7">
            <p className="text-xs uppercase tracking-widest text-[#965132]">
              NEARLY / Workspace
            </p>

            <h1 className="mt-2 font-serif text-3xl font-semibold text-[#2C361D]">
              {title}
            </h1>

            <p className="mt-2 text-sm text-[#777568]">
              {subtitle}
            </p>
          </div>

          {children}
        </main>
      </div>
    </div>
  );
}

function Panel({ children, className = "" }) {
  return (
    <section
      className={`rounded-2xl border border-[#E5DFD2] bg-[#FAF8F2] p-5 md:p-6 ${className}`}
    >
      {children}
    </section>
  );
}

function Status({ value }) {
  const styles = {
    Completed: "bg-[#E4EBDD] text-[#557342]",
    CONFIRMED: "bg-[#E4EBDD] text-[#557342]",
    Processing: "bg-[#F2E8D5] text-[#946C2F]",
    AWAITING_SHOPKEEPER: "bg-[#F2E8D5] text-[#946C2F]",
    Pending: "bg-[#F0E1D9] text-[#965132]",
    PENDING: "bg-[#F0E1D9] text-[#965132]",
    REJECTED: "bg-[#F0E1D9] text-[#965132]",
    Active: "bg-[#E4EBDD] text-[#557342]",
    New: "bg-[#F2E8D5] text-[#946C2F]",
  };

  return (
    <span
      className={`rounded-full px-3 py-1 text-[10px] font-semibold ${
        styles[value] || "bg-[#EAE5D9] text-[#666657]"
      }`}
    >
      {value}
    </span>
  );
}

function DataTable({ headers, children }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[600px] text-left text-sm">
        <thead className="bg-[#F4F0E6] text-[10px] uppercase tracking-wider text-[#97916D]">
          <tr>
            {headers.map((header) => (
              <th key={header} className="px-4 py-4">
                {header}
              </th>
            ))}
          </tr>
        </thead>

        <tbody className="divide-y divide-[#E5DFD2]">
          {children}
        </tbody>
      </table>
    </div>
  );
}

// --------------------------------------------------
// INVENTORY MANAGEMENT
// --------------------------------------------------

export function Inventory() {
  const navigate = useNavigate();

  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [query, setQuery] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [savingProduct, setSavingProduct] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saveSuccess, setSaveSuccess] = useState("");

  const [form, setForm] = useState({
    name: "",
    category: "Snacks",
    price: "",
    stock: "",
    supplier: "Metro Food Supplies",
  });

  useEffect(() => {
    const controller = new AbortController();

    async function loadInventory() {
      setLoading(true);
      setLoadError("");
      try {
        const data = await apiRequest(
          "/api/inventory",
          { signal: controller.signal },
          "Could not load live inventory."
        );
        if (!Array.isArray(data.products)) {
          throw new Error("The inventory response did not contain products.");
        }
        setItems(data.products.map(mapShopkeeperProduct));
      } catch (error) {
        if (!controller.signal.aborted) {
          setLoadError(error.message || "Could not load live inventory.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadInventory();
    return () => controller.abort();
  }, [refresh]);

  const lowStockItems = items.filter(
    (product) => product.stock <= product.minimumStock
  );

  const addProduct = async (e) => {
    e.preventDefault();
    setSaveError("");
    setSaveSuccess("");

    const name = form.name.trim();
    const price = Number(form.price);
    const stock = Number(form.stock);
    if (
      !name ||
      !form.price.trim() ||
      !Number.isFinite(price) ||
      price <= 0 ||
      !form.stock.trim() ||
      !Number.isInteger(stock) ||
      stock < 0
    ) {
      setSaveError("Enter a product name, a price above zero, and a whole-number stock quantity.");
      return;
    }

    setSavingProduct(true);
    try {
      const result = await apiRequest(
        "/api/inventory",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name,
            category: form.category,
            price,
            stock,
          }),
        },
        "Could not save this product."
      );
      if (!result.created || !result.product) {
        throw new Error("The backend did not confirm the product was saved.");
      }

      setForm({
        name: "",
        category: "Snacks",
        price: "",
        stock: "",
        supplier: "Metro Food Supplies",
      });
      setShowForm(false);
      setSaveSuccess(`${result.product.name} was added to the shared inventory.`);
      setRefresh((current) => current + 1);
    } catch (error) {
      setSaveError(error.message || "Could not save this product.");
    } finally {
      setSavingProduct(false);
    }
  };

  const changeStock = (id, amount) => {
    setItems((old) =>
      old.map((product) =>
        product.id === id
          ? {
              ...product,
              stock: Math.max(0, product.stock + amount),
              localDemo: true,
            }
          : product
      )
    );
  };

  const removeProduct = (id) => {
    setItems((old) => old.filter((product) => product.id !== id));
  };

  const prepareSupplierEmail = (product) => {
    const requestedQuantity = Math.max(
      10,
      product.minimumStock * 3 - product.stock
    );

    const details = `We would like to reorder ${product.name}.

Product: ${product.name}
Category: ${product.category}
Current available stock: ${product.stock}
Minimum stock level: ${product.minimumStock}
Requested quantity: ${requestedQuantity}
Unit: ${product.unit || "Units"}

Please confirm product availability, pricing and expected delivery timeline.

Kindly process this reorder request at the earliest.`;

    navigate("/shopkeeper/mail-drafter", {
      state: {
        type: "Stock Reorder Request",
        supplier: product.supplier,
        details,
        productName: product.name,
      },
    });
  };

  const visible = items.filter((product) =>
    product.name.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <Shell
      title="Inventory Management"
      subtitle="Manage products, prices and available stock."
    >
      <Panel className="mb-5">
        <p className="text-xs font-semibold uppercase tracking-wider text-[#965132]">
          Live inventory · shared backend data
        </p>
        <p className="mt-2 text-sm text-[#777568]">
          Product, price and stock values load from the backend. New products
          are saved to the shared catalog; stock adjustments and deletion
          remain local demo controls. Supplier names and the 20-unit
          low-stock threshold are sample metadata.
        </p>
        {saveSuccess && (
          <p role="status" className="mt-3 text-sm text-[#557342]">
            {saveSuccess}
          </p>
        )}
        {loading && (
          <p className="mt-3 text-xs text-[#777568]">Loading live inventory...</p>
        )}
        {loadError && (
          <div className="mt-3 flex flex-wrap items-center gap-3 text-sm text-[#965132]">
            <p role="alert">{loadError}</p>
            <button
              onClick={() => setRefresh((current) => current + 1)}
              className="font-semibold underline"
            >
              Retry
            </button>
          </div>
        )}
      </Panel>

      {/* INVENTORY SUMMARY */}
      <div className="mb-5 grid gap-4 sm:grid-cols-3">
        <Panel>
          <Package className="mb-3 text-[#965132]" size={22} />
          <p className="font-serif text-3xl text-[#2C361D]">
            {items.length}
          </p>
          <p className="mt-1 text-xs text-[#777568]">
            Total products
          </p>
        </Panel>

        <Panel>
          <CheckCircle className="mb-3 text-[#557342]" size={22} />
          <p className="font-serif text-3xl text-[#2C361D]">
            {items.length - lowStockItems.length}
          </p>
          <p className="mt-1 text-xs text-[#777568]">
            Healthy stock
          </p>
        </Panel>

        <Panel>
          <AlertTriangle className="mb-3 text-[#965132]" size={22} />
          <p className="font-serif text-3xl text-[#965132]">
            {lowStockItems.length}
          </p>
          <p className="mt-1 text-xs text-[#777568]">
            Low-stock products
          </p>
        </Panel>
      </div>

      {/* LOW STOCK ALERTS */}
      {lowStockItems.length > 0 && (
        <Panel className="mb-5 border border-[#E5B89F]">
          <div className="mb-4 flex items-center gap-3">
            <div className="rounded-xl bg-[#F0E1D9] p-3 text-[#965132]">
              <AlertTriangle size={22} />
            </div>

            <div>
              <h2 className="font-serif text-xl text-[#965132]">
                Low Stock Alerts
              </h2>

              <p className="text-xs text-[#777568]">
                {lowStockItems.length} product(s) need replenishment.
              </p>
            </div>
          </div>

          <div className="space-y-3">
            {lowStockItems.map((product) => (
              <div
                key={product.id}
                className="flex flex-col justify-between gap-3 rounded-xl bg-[#F4F0E6] p-4 sm:flex-row sm:items-center"
              >
                <div>
                  <p className="font-semibold text-[#2C361D]">
                    {product.name}
                  </p>

                  <p className="mt-1 text-xs text-[#965132]">
                    Only {product.stock} units remaining
                  </p>

                  <p className="mt-1 text-xs text-[#777568]">
                    Supplier: {product.supplier}
                  </p>
                </div>

                <button
                  onClick={() => prepareSupplierEmail(product)}
                  className="flex items-center justify-center gap-2 rounded-lg bg-[#965132] px-4 py-3 text-xs font-semibold text-white transition hover:bg-[#794126]"
                >
                  <Mail size={15} />
                  Draft Supplier Email
                </button>
              </div>
            ))}
          </div>
        </Panel>
      )}

      {/* SEARCH AND ADD PRODUCT */}
      <div className="mb-5 flex flex-col gap-3 sm:flex-row">
        <div className="flex flex-1 items-center gap-2 rounded-xl border border-[#E5DFD2] bg-[#FAF8F2] px-4 py-3">
          <Search size={17} className="text-[#97916D]" />

          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search products..."
            className="w-full bg-transparent text-sm outline-none"
          />
        </div>

        <button
          onClick={() => setShowForm(!showForm)}
          className="flex items-center justify-center gap-2 rounded-xl bg-[#2C361D] px-5 py-3 text-sm text-white hover:bg-[#965132]"
        >
          <Plus size={17} />
          Add product
        </button>
      </div>

      {/* ADD PRODUCT FORM */}
      {showForm && (
        <Panel className="mb-5">
          <h2 className="mb-4 font-serif text-xl text-[#2C361D]">
            Add a product
          </h2>

          <form
            onSubmit={addProduct}
            className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
          >
            <input
              required
              placeholder="Product name"
              value={form.name}
              onChange={(e) =>
                setForm({ ...form, name: e.target.value })
              }
              className="rounded-lg border border-[#DED7C8] bg-white px-3 py-3 text-sm"
            />

            <select
              value={form.category}
              onChange={(e) =>
                setForm({ ...form, category: e.target.value })
              }
              className="rounded-lg border border-[#DED7C8] bg-white px-3 py-3 text-sm"
            >
              {[
                "Snacks",
                "Dairy",
                "Staples",
                "Instant Food",
                "Beverages",
                "Fresh",
              ].map((category) => (
                <option key={category}>{category}</option>
              ))}
            </select>

            <input
              required
              min="0.01"
              step="0.01"
              type="number"
              placeholder="Price (₹)"
              value={form.price}
              onChange={(e) =>
                setForm({ ...form, price: e.target.value })
              }
              className="rounded-lg border border-[#DED7C8] bg-white px-3 py-3 text-sm"
            />

            <input
              required
              min="0"
              step="1"
              type="number"
              placeholder="Stock quantity"
              value={form.stock}
              onChange={(e) =>
                setForm({ ...form, stock: e.target.value })
              }
              className="rounded-lg border border-[#DED7C8] bg-white px-3 py-3 text-sm"
            />

            {saveError && (
              <p role="alert" className="text-sm text-[#965132] sm:col-span-2 lg:col-span-3">
                {saveError}
              </p>
            )}

            <select
              value={form.supplier}
              onChange={(e) =>
                setForm({ ...form, supplier: e.target.value })
              }
              className="rounded-lg border border-[#DED7C8] bg-white px-3 py-3 text-sm"
            >
              {initialSuppliers.map((supplier) => (
                <option key={supplier.id} value={supplier.name}>
                  {supplier.name}
                </option>
              ))}
            </select>

            <button
              disabled={savingProduct}
              className="rounded-lg bg-[#965132] px-4 py-3 text-sm font-semibold text-white disabled:opacity-50"
            >
              {savingProduct ? "Saving..." : "Save product"}
            </button>
          </form>
        </Panel>
      )}

      {/* PRODUCT TABLE */}
      <Panel className="p-0">
        <div className="border-b border-[#E5DFD2] p-5">
          <h2 className="font-serif text-xl text-[#2C361D]">
            Products ({visible.length})
          </h2>
        </div>

        <DataTable
          headers={[
            "Product",
            "Category",
            "Price",
            "Stock",
            "Supplier",
            "Actions",
          ]}
        >
          {visible.map((product) => (
            <tr key={product.id}>
              <td className="px-4 py-4 font-semibold text-[#2C361D]">
                {product.name}
                <span className="mt-1 block text-[10px] font-normal text-[#97916D]">
                  {product.localDemo ? "Local demo change" : "Live backend data"}
                </span>
              </td>

              <td className="px-4 py-4 text-[#777568]">
                {product.category}
              </td>

              <td className="px-4 py-4">
                ₹{product.price}
              </td>

              <td className="px-4 py-4">
                <span
                  className={
                    product.stock <= product.minimumStock
                      ? "font-semibold text-[#965132]"
                      : "text-[#557342]"
                  }
                >
                  {product.stock}
                </span>

                <div className="mt-1 flex gap-1">
                  <button
                    onClick={() => changeStock(product.id, -1)}
                    className="rounded bg-[#EAE5D9] px-2"
                    aria-label="Decrease stock"
                  >
                    −
                  </button>

                  <button
                    onClick={() => changeStock(product.id, 1)}
                    className="rounded bg-[#EAE5D9] px-2"
                    aria-label="Increase stock"
                  >
                    +
                  </button>
                </div>
              </td>

              <td className="px-4 py-4 text-xs text-[#777568]">
                {product.supplier}
              </td>

              <td className="px-4 py-4">
                <button
                  onClick={() => removeProduct(product.id)}
                  aria-label={`Delete ${product.name}`}
                  className="text-[#965132]"
                >
                  <Trash2 size={17} />
                </button>
              </td>
            </tr>
          ))}
        </DataTable>
      </Panel>
    </Shell>
  );
}

// --------------------------------------------------
// ORDERS
// --------------------------------------------------

export function Orders() {
  const [list, setList] = useState([]);
  const [ordersLoading, setOrdersLoading] = useState(true);
  const [ordersError, setOrdersError] = useState("");
  const [ordersRefresh, setOrdersRefresh] = useState(0);
  const [decisionInProgress, setDecisionInProgress] = useState("");
  const [decisionError, setDecisionError] = useState("");
  const [decisionMessage, setDecisionMessage] = useState("");
  const [lookupId, setLookupId] = useState("");
  const [liveOrder, setLiveOrder] = useState(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [lookupError, setLookupError] = useState("");

  useEffect(() => {
    let active = true;
    let fetching = false;

    const refreshOrders = async () => {
      if (fetching) return;
      fetching = true;
      try {
        const data = await apiRequest(
          "/api/shopkeeper/orders",
          { cache: "no-store" },
          "Could not load live orders."
        );
        if (!Array.isArray(data.orders)) {
          throw new Error("The backend returned an invalid orders list.");
        }
        if (active) {
          setList(data.orders);
          setOrdersError("");
        }
      } catch (error) {
        if (active) {
          setOrdersError(error.message || "Could not load live orders.");
        }
      } finally {
        fetching = false;
        if (active) setOrdersLoading(false);
      }
    };

    void refreshOrders();
    const intervalId = window.setInterval(refreshOrders, 5000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [ordersRefresh]);

  const decideOrder = async (orderId, action) => {
    if (decisionInProgress) return;
    setDecisionInProgress(`${orderId}:${action}`);
    setDecisionError("");
    setDecisionMessage("");
    try {
      const result = await apiRequest(
        `/api/shopkeeper/orders/${encodeURIComponent(orderId)}/${action}`,
        { method: "POST" },
        `Could not ${action} this order.`
      );
      if (action === "accept" ? result.accepted !== true : result.rejected !== true) {
        throw new Error(result.error || `The order was not ${action}ed.`);
      }
      setDecisionMessage(
        action === "accept"
          ? `Order ${orderId} accepted. Stock and rewards were finalized.`
          : `Order ${orderId} rejected. Stock and rewards were unchanged.`
      );
      setOrdersRefresh((current) => current + 1);
    } catch (error) {
      setDecisionError(error.message || `Could not ${action} this order.`);
    } finally {
      setDecisionInProgress("");
    }
  };

  const lookupOrder = async (event) => {
    event.preventDefault();
    const orderId = lookupId.trim();
    if (!orderId || lookupLoading) return;

    setLookupLoading(true);
    setLookupError("");
    setLiveOrder(null);
    try {
      const data = await apiRequest(
        `/api/order/${encodeURIComponent(orderId)}`,
        {},
        "Could not look up this order."
      );
      if (!data.found || !data.order) {
        throw new Error("No live order was found for that ID.");
      }
      setLiveOrder(data.order);
    } catch (error) {
      setLookupError(error.message || "Could not look up this order.");
    } finally {
      setLookupLoading(false);
    }
  };

  return (
    <Shell
      title="Orders"
      subtitle="Live customer orders from the backend. Access control is demo-only."
    >
      <Panel className="mb-5">
        <h2 className="font-serif text-xl text-[#2C361D]">
          Look up a live order
        </h2>
        <p className="mt-1 text-xs text-[#777568]">
          Orders below refresh automatically every five seconds.
        </p>
        <form onSubmit={lookupOrder} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input
            value={lookupId}
            onChange={(event) => setLookupId(event.target.value)}
            placeholder="Order ID"
            className="min-w-0 flex-1 rounded-lg border border-[#DED7C8] bg-white px-4 py-3 text-sm"
          />
          <button
            disabled={!lookupId.trim() || lookupLoading}
            className="rounded-lg bg-[#2C361D] px-5 py-3 text-sm text-white disabled:opacity-50"
          >
            {lookupLoading ? "Looking up..." : "Look up order"}
          </button>
        </form>
        {lookupError && (
          <p role="alert" className="mt-3 text-sm text-[#965132]">
            {lookupError}
          </p>
        )}
        {liveOrder && (
          <div className="mt-4 rounded-xl border border-[#E5DFD2] bg-[#F4F0E6] p-4">
            <div className="flex flex-wrap justify-between gap-2">
              <p className="font-semibold text-[#2C361D]">
                Live order {liveOrder.id}
              </p>
              <Status value={liveOrder.status} />
            </div>
            <p className="mt-2 text-sm text-[#777568]">
              Customer ID: {liveOrder.customer_id}
            </p>
            <div className="mt-3 space-y-2">
              {(liveOrder.items || []).map((item) => (
                <div
                  key={`${item.product_id}-${item.product_name}`}
                  className="flex justify-between gap-3 text-sm"
                >
                  <span>{item.quantity} × {item.product_name}</span>
                  <span>
                    ₹{Number(item.line_total ?? item.quantity * item.unit_price).toFixed(2)}
                  </span>
                </div>
              ))}
            </div>
            <p className="mt-3 border-t border-[#DED7C8] pt-3 text-right text-sm font-semibold text-[#2C361D]">
              Total: ₹{Number(liveOrder.total || 0).toFixed(2)}
            </p>
          </div>
        )}
      </Panel>

      <div className="mb-5 grid gap-4 sm:grid-cols-3">
        <Panel>
          <ShoppingCart className="mb-3 text-[#965132]" />
          <p className="font-serif text-3xl text-[#2C361D]">
            {list.length}
          </p>
          <p className="text-xs text-[#777568]">Total orders</p>
        </Panel>

        <Panel>
          <Clock className="mb-3 text-[#946C2F]" />
          <p className="font-serif text-3xl text-[#2C361D]">
            {list.filter((order) => ["PENDING", "AWAITING_SHOPKEEPER"].includes(String(order.status).toUpperCase())).length}
          </p>
          <p className="text-xs text-[#777568]">Pending orders</p>
        </Panel>
        <Panel>
          <CheckCircle className="mb-3 text-[#557342]" />
          <p className="font-serif text-3xl text-[#2C361D]">
            {list.filter((order) => String(order.status).toUpperCase() === "CONFIRMED").length}
          </p>
          <p className="text-xs text-[#777568]">Confirmed orders</p>
        </Panel>
      </div>
      <p className="mb-3 text-[10px] font-semibold uppercase tracking-wider text-[#97916D]">
        Live order counts · shared backend database
      </p>

      {ordersError && (
        <p role="alert" className="mb-3 rounded-lg bg-[#F0E1D9] px-4 py-3 text-sm text-[#965132]">
          {ordersError} {list.length > 0 ? "Showing the last successful results." : ""}
        </p>
      )}

      {decisionError && (
        <p role="alert" className="mb-3 rounded-lg bg-[#F0E1D9] px-4 py-3 text-sm text-[#965132]">
          {decisionError}
        </p>
      )}
      {decisionMessage && (
        <p role="status" className="mb-3 rounded-lg bg-[#E7EBDD] px-4 py-3 text-sm text-[#2C361D]">
          {decisionMessage}
        </p>
      )}

      <Panel className="p-0">
        <div className="border-b border-[#E5DFD2] p-5">
          <h2 className="font-serif text-xl text-[#2C361D]">
            Customer orders
          </h2>
          <p className="mt-1 text-xs text-[#97916D]">
            Live database data · decisions are available after customer approval
          </p>
        </div>

        <DataTable
          headers={[
            "Order ID",
            "Customer",
            "Items",
            "Date",
            "Amount",
            "Status",
            "Actions",
          ]}
        >
          {ordersLoading && list.length === 0 ? (
            <tr>
              <td colSpan={7} className="px-4 py-8 text-center text-sm text-[#777568]">
                Loading orders…
              </td>
            </tr>
          ) : ordersError && list.length === 0 ? (
            <tr>
              <td colSpan={7} className="px-4 py-8 text-center text-sm text-[#965132]">
                Orders could not be loaded.
              </td>
            </tr>
          ) : list.length === 0 ? (
            <tr>
              <td colSpan={7} className="px-4 py-8 text-center text-sm text-[#777568]">
                No customer orders yet.
              </td>
            </tr>
          ) : (
            list.map((order) => (
              <tr key={order.id}>
                <td className="px-4 py-4 font-semibold">{order.id}</td>
                <td className="px-4 py-4">
                  <div>{order.customer_name || "Customer"}</div>
                  <div className="text-xs text-[#777568]">
                    {order.customer_id}
                    {order.customer_phone ? ` · ${order.customer_phone}` : ""}
                  </div>
                </td>
                <td className="px-4 py-4 text-xs">
                  {(order.items || []).length > 0 ? (
                    order.items.map((item, index) => (
                      <div key={`${item.product_id}-${index}`}>
                        {item.quantity} × {item.product_name}
                      </div>
                    ))
                  ) : (
                    <span className="text-[#777568]">No item details</span>
                  )}
                </td>
                <td className="px-4 py-4 text-xs text-[#777568]">
                  {order.created_at || "—"}
                </td>
                <td className="px-4 py-4 font-semibold">
                  ₹{Number(order.total || 0).toFixed(2)}
                </td>
                <td className="px-4 py-4">
                  <Status value={order.status || "UNKNOWN"} />
                </td>
                <td className="px-4 py-4">
                  {String(order.status).toUpperCase() === "AWAITING_SHOPKEEPER" ? (
                    <div className="flex flex-wrap gap-2">
                      <button
                        onClick={() => decideOrder(order.id, "accept")}
                        disabled={Boolean(decisionInProgress)}
                        className="rounded-full bg-[#2C361D] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                      >
                        {decisionInProgress === `${order.id}:accept` ? "Accepting…" : "Approve"}
                      </button>
                      <button
                        onClick={() => decideOrder(order.id, "reject")}
                        disabled={Boolean(decisionInProgress)}
                        className="rounded-full border border-[#965132] px-3 py-1.5 text-xs font-medium text-[#965132] disabled:opacity-50"
                      >
                        {decisionInProgress === `${order.id}:reject` ? "Rejecting…" : "Reject"}
                      </button>
                    </div>
                  ) : String(order.status).toUpperCase() === "PENDING" ? (
                    <span className="text-xs text-[#777568]">Awaiting customer approval</span>
                  ) : (
                    <span className="text-xs text-[#777568]">—</span>
                  )}
                </td>
              </tr>
            ))
          )}
        </DataTable>
      </Panel>
    </Shell>
  );
}

// --------------------------------------------------
// CUSTOMERS
// --------------------------------------------------

export function Customers() {
  const [customerId, setCustomerId] = useState("C001");
  const [liveCustomer, setLiveCustomer] = useState(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [lookupError, setLookupError] = useState("");

  const people = [
    ["Rahul Sharma", "rahul@example.com", "12", "₹3,450"],
    ["Priya Kumar", "priya@example.com", "8", "₹2,180"],
    ["Arjun Nair", "arjun@example.com", "5", "₹1,250"],
    ["Sneha Rao", "sneha@example.com", "9", "₹2,790"],
  ];

  const lookupCustomer = async (event) => {
    event.preventDefault();
    const id = customerId.trim();
    if (!id || lookupLoading) return;

    setLookupLoading(true);
    setLookupError("");
    setLiveCustomer(null);
    try {
      const data = await apiRequest(
        `/api/customers/${encodeURIComponent(id)}`,
        {},
        "Could not look up this customer."
      );
      setLiveCustomer(data);
    } catch (error) {
      setLookupError(error.message || "Could not look up this customer.");
    } finally {
      setLookupLoading(false);
    }
  };

  return (
    <Shell
      title="Customers"
      subtitle="A snapshot of your neighbourhood customers."
    >
      <Panel className="mb-5">
        <h2 className="font-serif text-xl text-[#2C361D]">
          Look up a live customer
        </h2>
        <p className="mt-1 text-xs text-[#777568]">
          Fetches customer details and rewards for a specific backend customer ID.
        </p>
        <form onSubmit={lookupCustomer} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input
            value={customerId}
            onChange={(event) => setCustomerId(event.target.value)}
            placeholder="Customer ID"
            className="min-w-0 flex-1 rounded-lg border border-[#DED7C8] bg-white px-4 py-3 text-sm"
          />
          <button
            disabled={!customerId.trim() || lookupLoading}
            className="rounded-lg bg-[#2C361D] px-5 py-3 text-sm text-white disabled:opacity-50"
          >
            {lookupLoading ? "Looking up..." : "Look up customer"}
          </button>
        </form>
        {lookupError && (
          <p role="alert" className="mt-3 text-sm text-[#965132]">
            {lookupError}
          </p>
        )}
        {liveCustomer && (
          <div className="mt-4 grid gap-3 rounded-xl border border-[#E5DFD2] bg-[#F4F0E6] p-4 sm:grid-cols-2">
            <p className="text-sm text-[#777568]">
              Customer:{" "}
              <span className="font-semibold text-[#2C361D]">
                {liveCustomer.customer?.name} ({liveCustomer.customer_id})
              </span>
            </p>
            <p className="text-sm text-[#777568]">
              Phone:{" "}
              <span className="font-semibold text-[#2C361D]">
                {liveCustomer.customer?.phone || "Not available"}
              </span>
            </p>
            <p className="text-sm text-[#777568]">
              Reward points:{" "}
              <span className="font-semibold text-[#2C361D]">
                {liveCustomer.reward_points}
              </span>
            </p>
            <p className="text-sm text-[#777568]">
              Confirmed orders:{" "}
              <span className="font-semibold text-[#2C361D]">
                {liveCustomer.completed_orders}
              </span>
            </p>
            <p className="text-sm text-[#777568]">
              Total spent:{" "}
              <span className="font-semibold text-[#2C361D]">
                ₹{Number(liveCustomer.total_spent || 0).toFixed(2)}
              </span>
            </p>
          </div>
        )}
      </Panel>

      <p className="mb-3 text-[10px] font-semibold uppercase tracking-wider text-[#97916D]">
        Sample customer metrics and directory · demo data, not live records
      </p>
      <div className="grid gap-4 sm:grid-cols-3">
        {[
          ["248", "Total customers"],
          ["34", "Repeat customers"],
          ["18", "New this week"],
        ].map(([value, label]) => (
          <Panel key={label}>
            <Users className="mb-3 text-[#965132]" />
            <p className="font-serif text-3xl text-[#2C361D]">
              {value}
            </p>
            <p className="mt-1 text-xs text-[#777568]">
              {label}
            </p>
          </Panel>
        ))}
      </div>

      <Panel className="mt-5 p-0">
        <div className="p-5">
          <h2 className="font-serif text-xl text-[#2C361D]">
            Customer directory
          </h2>
        </div>

        <DataTable
          headers={["Customer", "Email", "Orders", "Total spent"]}
        >
          {people.map((person) => (
            <tr key={person[1]}>
              {person.map((value, index) => (
                <td key={index} className="px-4 py-4">
                  {value}
                </td>
              ))}
            </tr>
          ))}
        </DataTable>
      </Panel>
    </Shell>
  );
}

// --------------------------------------------------
// BUSINESS INSIGHTS
// --------------------------------------------------

export function Insights() {
  const metrics = [
    [
      "Best-selling category",
      "Snacks",
      "Your strongest category in this demo period.",
    ],
    [
      "Popular product",
      "Maggi Noodles",
      "Frequently appearing in sample orders.",
    ],
    [
      "Restock priority",
      "Milk and salt",
      "Review products with low available stock.",
    ],
    [
      "Repeat purchase trend",
      "Growing",
      "Customer activity sample suggests repeat orders.",
    ],
  ];

  return (
    <Shell
      title="Business Insights"
      subtitle="Understand sales patterns and opportunities in your store."
    >
      <p className="mb-4 text-[10px] font-semibold uppercase tracking-wider text-[#97916D]">
        Demo analytics · sample values, not calculated from live orders
      </p>
      <div className="grid gap-4 md:grid-cols-2">
        {metrics.map(([label, value, detail]) => (
          <Panel key={label}>
            <p className="text-xs uppercase tracking-wider text-[#97916D]">
              {label}
            </p>

            <h2 className="mt-3 font-serif text-2xl text-[#2C361D]">
              {value}
            </h2>

            <p className="mt-2 text-sm text-[#777568]">
              {detail}
            </p>
          </Panel>
        ))}
      </div>

      <Panel className="mt-5">
        <div className="flex items-center gap-2">
          <Sparkles size={18} className="text-[#965132]" />
          <h2 className="font-serif text-xl text-[#2C361D]">
            AI recommendation
          </h2>
        </div>

        <p className="mt-3 text-sm leading-6 text-[#666657]">
          Review fast-moving products regularly and consider
          replenishing low-stock essentials before peak shopping hours.
        </p>

        <p className="mt-4 text-[10px] text-[#97916D]">
          DEMO RECOMMENDATION · NOT LIVE ANALYTICS
        </p>
      </Panel>
    </Shell>
  );
}

// --------------------------------------------------
// SUPPLIERS
// --------------------------------------------------

export function Suppliers() {
  const [list, setList] = useState(initialSuppliers);

  const [form, setForm] = useState({
    name: "",
    category: "General",
    contact: "",
    email: "",
  });

  const addSupplier = (e) => {
    e.preventDefault();

    if (!form.name.trim()) return;

    setList((old) => [
      ...old,
      {
        id: Date.now(),
        ...form,
        status: "New",
      },
    ]);

    setForm({
      name: "",
      category: "General",
      contact: "",
      email: "",
    });
  };

  return (
    <Shell
      title="Suppliers"
      subtitle="Keep track of supplier contacts and replenishment partners."
    >
      <p className="mb-4 text-[10px] font-semibold uppercase tracking-wider text-[#97916D]">
        Demo supplier directory · saved only in this browser session
      </p>
      <Panel>
        <h2 className="font-serif text-xl text-[#2C361D]">
          Add supplier
        </h2>

        <form onSubmit={addSupplier} className="mt-4 space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <input
              required
              value={form.name}
              onChange={(e) =>
                setForm({ ...form, name: e.target.value })
              }
              placeholder="Supplier / company name"
              className="rounded-lg border border-[#DED7C8] bg-white px-4 py-3 text-sm"
            />

            <input
              value={form.category}
              onChange={(e) =>
                setForm({ ...form, category: e.target.value })
              }
              placeholder="Product category"
              className="rounded-lg border border-[#DED7C8] bg-white px-4 py-3 text-sm"
            />

            <input
              value={form.contact}
              onChange={(e) =>
                setForm({ ...form, contact: e.target.value })
              }
              placeholder="Phone number"
              className="rounded-lg border border-[#DED7C8] bg-white px-4 py-3 text-sm"
            />

            <input
              type="email"
              value={form.email}
              onChange={(e) =>
                setForm({ ...form, email: e.target.value })
              }
              placeholder="Email address"
              className="rounded-lg border border-[#DED7C8] bg-white px-4 py-3 text-sm"
            />
          </div>

          <button className="rounded-lg bg-[#2C361D] px-5 py-3 text-sm text-white">
            <Plus size={15} className="mr-2 inline" />
            Add supplier
          </button>
        </form>
      </Panel>

      <Panel className="mt-5 p-0">
        <div className="p-5">
          <h2 className="font-serif text-xl text-[#2C361D]">
            Supplier directory
          </h2>
          <p className="mt-1 text-[10px] uppercase tracking-wider text-[#97916D]">
            Sample contacts · not connected to a supplier API
          </p>
        </div>

        <DataTable
          headers={[
            "Supplier",
            "Category",
            "Contact",
            "Email",
            "Status",
          ]}
        >
          {list.map((supplier) => (
            <tr key={supplier.id}>
              <td className="px-4 py-4 font-semibold">
                {supplier.name}
              </td>

              <td className="px-4 py-4">{supplier.category}</td>

              <td className="px-4 py-4">{supplier.contact}</td>

              <td className="px-4 py-4">{supplier.email}</td>

              <td className="px-4 py-4">
                <Status value={supplier.status} />
              </td>
            </tr>
          ))}
        </DataTable>
      </Panel>
    </Shell>
  );
}

// --------------------------------------------------
// SHOPKEEPER AI
// --------------------------------------------------

export function ShopkeeperAI() {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Hello! This is the NEARLY shopkeeper AI demo. It is not connected to live store analytics or the customer-order assistant.",
    },
  ]);

  const [input, setInput] = useState("");

  const send = (e) => {
    e.preventDefault();

    if (!input.trim()) return;

    const question = input.trim();

    setMessages((old) => [
      ...old,
      { role: "user", text: question },
    ]);

    setInput("");

    setTimeout(() => {
      setMessages((old) => [
        ...old,
        {
          role: "assistant",
          text: "Thanks! This shopkeeper AI screen is ready for backend integration. In this demo, I can show the interface, but I don't yet have access to live inventory or business data.",
        },
      ]);
    }, 450);
  };

  return (
    <Shell
      title="NEARLY AI"
      subtitle="Your store operations companion."
    >
      <div className="mx-auto flex h-[65vh] max-w-3xl flex-col overflow-hidden rounded-2xl bg-[#2C361D] text-[#F4F0E6] shadow-sm">
        <div className="flex items-center gap-3 border-b border-white/10 p-5">
          <div className="rounded-full bg-[#465239] p-3">
            <Bot className="text-[#CDB694]" />
          </div>

          <div>
            <h2 className="font-serif text-xl">
              Shopkeeper Assistant
            </h2>
            <p className="text-xs text-[#CDB694]">
              Demo only · no live analytics connection
            </p>
          </div>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.map((message, index) => (
            <div
              key={index}
              className={`flex ${
                message.role === "user"
                  ? "justify-end"
                  : "justify-start"
              }`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-6 ${
                  message.role === "user"
                    ? "bg-[#CDB694] text-[#25291F]"
                    : "bg-[#414B34]"
                }`}
              >
                {message.text}
              </div>
            </div>
          ))}

          {messages.length === 1 && (
            <div className="flex flex-wrap gap-2">
              {[
                "What products are low in stock?",
                "How can I improve sales?",
                "Help me plan a supplier order",
              ].map((question) => (
                <button
                  key={question}
                  onClick={() => setInput(question)}
                  className="rounded-full border border-white/20 px-3 py-2 text-xs hover:bg-white/10"
                >
                  {question}
                </button>
              ))}
            </div>
          )}
        </div>

        <form
          onSubmit={send}
          className="flex gap-2 border-t border-white/10 p-4"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about your store..."
            className="min-w-0 flex-1 rounded-full bg-[#414B34] px-5 py-3 text-sm text-white outline-none placeholder:text-[#B5B5A7]"
          />

          <button
            className="rounded-full bg-[#CDB694] p-3 text-[#25291F]"
            aria-label="Send"
          >
            <Send size={18} />
          </button>
        </form>
      </div>
    </Shell>
  );
}

// --------------------------------------------------
// STORE UPDATES
// --------------------------------------------------

export function Updates() {
  const updates = [
    [
      "Low stock alert",
      "Review products that have reached their reorder level.",
      "Inventory",
      "Needs attention",
    ],
    [
      "New order received",
      "A new customer order has been placed.",
      "Orders",
      "New",
    ],
    [
      "Weekly summary",
      "Review your weekly store performance.",
      "Insights",
      "Information",
    ],
    [
      "Supplier reminder",
      "Review your next replenishment order.",
      "Suppliers",
      "Reminder",
    ],
  ];

  return (
    <Shell
      title="Store Updates"
      subtitle="Important activity and reminders for your store."
    >
      <p className="mb-4 text-[10px] font-semibold uppercase tracking-wider text-[#97916D]">
        Sample updates · not generated from live backend activity
      </p>
      <div className="space-y-3">
        {updates.map(([title, body, category, status], index) => (
          <Panel
            key={title}
            className="flex flex-col gap-3 sm:flex-row sm:items-center"
          >
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#EAE5D9] text-[#965132]">
              {index === 0 ? (
                <AlertTriangle />
              ) : index === 1 ? (
                <ShoppingCart />
              ) : index === 2 ? (
                <ArrowUpRight />
              ) : (
                <Truck />
              )}
            </div>

            <div className="flex-1">
              <h3 className="font-semibold text-[#2C361D]">
                {title}
              </h3>

              <p className="mt-1 text-sm text-[#777568]">
                {body}
              </p>

              <p className="mt-2 text-[10px] uppercase tracking-wider text-[#97916D]">
                {category}
              </p>
            </div>

            <span className="w-fit rounded-full bg-[#EAE5D9] px-3 py-1 text-[10px] text-[#666657]">
              {status}
            </span>
          </Panel>
        ))}
      </div>
    </Shell>
  );
}

// --------------------------------------------------
// SUPPLIER MAIL DRAFTER
// --------------------------------------------------

export function MailDrafter() {
  const location = useLocation();

  const incoming = location.state || {};

  const [type, setType] = useState(
    incoming.type || "Stock Reorder Request"
  );

  const [supplier, setSupplier] = useState(
    incoming.supplier || "Fresh Dairy Distributors"
  );

  const [details, setDetails] = useState(
    incoming.details ||
      "We would like to reorder our fast-moving products."
  );

  const [draft, setDraft] = useState("");

  const [copied, setCopied] = useState(false);

  const generate = (e) => {
    e.preventDefault();

    const email = `Subject: ${type} – NEARLY Store

Dear ${supplier},

I hope you are doing well.

${details}

Please share the availability, pricing and expected delivery timeline.

Thank you,
NEARLY Store`;

    setDraft(email);
    setCopied(false);
  };

  const copy = async () => {
    if (!draft) return;

    try {
      await navigator.clipboard.writeText(draft);
      setCopied(true);
    } catch {
      alert(
        "Copy was unavailable. Please select and copy the draft manually."
      );
    }
  };

  return (
    <Shell
      title="Supplier Mail Drafter"
      subtitle="Prepare professional supplier emails in seconds."
    >
      <p className="mb-4 text-[10px] font-semibold uppercase tracking-wider text-[#97916D]">
        Supplier details are local demo data; this tool only creates a draft.
      </p>
      <div className="grid gap-5 xl:grid-cols-2">
        <Panel>
          <div className="flex items-center gap-2">
            <Mail className="text-[#965132]" />
            <h2 className="font-serif text-xl text-[#2C361D]">
              Email details
            </h2>
          </div>

          {incoming.productName && (
            <div className="mt-4 rounded-xl bg-[#EAE5D9] p-3 text-xs text-[#2C361D]">
              <CheckCircle className="mr-2 inline text-[#557342]" size={15} />
              Reorder request prepared for:{" "}
              <strong>{incoming.productName}</strong>
            </div>
          )}

          <form onSubmit={generate} className="mt-5 space-y-4">
            <label className="block text-xs font-semibold text-[#666657]">
              Email purpose

              <select
                value={type}
                onChange={(e) => setType(e.target.value)}
                className="mt-2 w-full rounded-lg border border-[#DED7C8] bg-white px-3 py-3 text-sm"
              >
                {[
                  "Stock Reorder Request",
                  "Price Enquiry",
                  "Product Availability",
                  "Delivery Follow-up",
                  "Payment Reminder",
                ].map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>

            <label className="block text-xs font-semibold text-[#666657]">
              Supplier name

              <input
                value={supplier}
                onChange={(e) => setSupplier(e.target.value)}
                className="mt-2 w-full rounded-lg border border-[#DED7C8] bg-white px-3 py-3 text-sm"
              />
            </label>

            <label className="block text-xs font-semibold text-[#666657]">
              Message details

              <textarea
                rows={7}
                value={details}
                onChange={(e) => setDetails(e.target.value)}
                className="mt-2 w-full rounded-lg border border-[#DED7C8] bg-white p-3 text-sm"
              />
            </label>

            <button className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#2C361D] px-5 py-3 text-sm font-semibold text-white hover:bg-[#965132]">
              <Sparkles size={17} />
              Generate Email Draft
            </button>
          </form>
        </Panel>

        <Panel>
          <h2 className="font-serif text-xl text-[#2C361D]">
            Email preview
          </h2>

          <p className="mt-1 text-xs text-[#97916D]">
            Review and copy the generated message before sending.
          </p>

          {draft ? (
            <>
              <textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                rows={17}
                className="mt-5 w-full rounded-xl border border-[#DED7C8] bg-white p-4 text-sm leading-6 text-[#444] outline-none"
              />

              <button
                onClick={copy}
                className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl bg-[#965132] px-5 py-3 text-sm text-white"
              >
                <ClipboardList size={16} />
                {copied ? "Copied successfully!" : "Copy Email Draft"}
              </button>
            </>
          ) : (
            <div className="mt-5 flex min-h-64 flex-col items-center justify-center rounded-xl border border-dashed border-[#D8D0C0] p-6 text-center">
              <Mail size={30} className="text-[#97916D]" />

              <p className="mt-3 text-sm font-semibold text-[#2C361D]">
                Your draft will appear here
              </p>

              <p className="mt-1 text-xs text-[#97916D]">
                Fill in the details and generate an email.
              </p>
            </div>
          )}

          <p className="mt-4 text-[10px] text-[#97916D]">
            This tool creates an email draft only. It does not send emails.
          </p>
        </Panel>
      </div>
    </Shell>
  );
}
