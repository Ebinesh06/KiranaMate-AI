
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  ArrowUp,
  Bot,
  Check,
  Plus,
  ShoppingBag,
  Sparkles,
  X,
} from "lucide-react";

import { useCart } from "../../context/CartContext.jsx";
import { apiRequest, mapInventoryProduct } from "../../api.js";

const CUSTOMER_ID = "C001";

export default function AIChat() {
  const navigate = useNavigate();
  const { addToCart } = useCart();

  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Hey there! Welcome to NEARLY. What can I help you find today?",
    },
  ]);

  const [message, setMessage] = useState("");
  const [addedItems, setAddedItems] = useState([]);
  const [selectedCategory, setSelectedCategory] = useState("All");
  const [catalog, setCatalog] = useState([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState("");
  const [catalogRefresh, setCatalogRefresh] = useState(0);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState("");
  const [pendingApproval, setPendingApproval] = useState(null);
  const [approvalError, setApprovalError] = useState("");
  const [trackedOrderIds, setTrackedOrderIds] = useState([]);
  const orderRequestInProgress = useRef(false);

  useEffect(() => {
    const controller = new AbortController();

    async function loadCatalog() {
      setCatalogLoading(true);
      setCatalogError("");
      try {
        const data = await apiRequest(
          "/api/inventory",
          { signal: controller.signal },
          "Could not load store products."
        );
        if (!Array.isArray(data.products)) {
          throw new Error("The inventory response did not contain products.");
        }
        setCatalog(data.products.map(mapInventoryProduct));
      } catch (error) {
        if (!controller.signal.aborted) {
          setCatalogError(error.message || "Could not load store products.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setCatalogLoading(false);
        }
      }
    }

    loadCatalog();
    return () => controller.abort();
  }, [catalogRefresh]);

  useEffect(() => {
    if (trackedOrderIds.length === 0) return undefined;

    let active = true;
    const polling = new Set();
    const completed = new Set();
    const refreshStatus = async (orderId) => {
      if (polling.has(orderId) || completed.has(orderId)) return;
      polling.add(orderId);
      try {
        const data = await apiRequest(
          `/api/order/${encodeURIComponent(orderId)}`,
          { cache: "no-store" },
          "Could not refresh order status."
        );
        const status = data.order?.status;
        if (!active || !["CONFIRMED", "REJECTED"].includes(status)) return;

        completed.add(orderId);
        setTrackedOrderIds((current) => current.filter((id) => id !== orderId));
        setMessages((current) => [
          ...current,
          {
            role: "assistant",
            text:
              status === "CONFIRMED"
                ? `The shopkeeper accepted order ${orderId}. Stock and rewards have now been finalized.`
                : `The shopkeeper rejected order ${orderId}. Stock and rewards were not changed.`,
          },
        ]);
      } catch (error) {
        if (active) {
          setChatError(error.message || "Could not refresh order status.");
        }
      } finally {
        polling.delete(orderId);
      }
    };

    trackedOrderIds.forEach((orderId) => void refreshStatus(orderId));
    const intervalId = window.setInterval(() => {
      trackedOrderIds.forEach((orderId) => void refreshStatus(orderId));
    }, 5000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [trackedOrderIds]);

  const categories = useMemo(
    () => ["All", ...new Set(catalog.map((item) => item.category))],
    [catalog]
  );

  const filteredProducts = useMemo(
    () =>
      selectedCategory === "All"
        ? catalog
        : catalog.filter((item) => item.category === selectedCategory),
    [catalog, selectedCategory]
  );

  const sendMessage = async () => {
    if (!message.trim() || orderRequestInProgress.current || pendingApproval) return;

    const userMessage = message.trim();
    const history = messages.map((item) => ({
      role: item.role,
      content: item.text,
    }));

    setMessages((current) => [
      ...current,
      { role: "user", text: userMessage },
    ]);

    setMessage("");
    setChatError("");
    orderRequestInProgress.current = true;
    setChatLoading(true);

    try {
      const data = await apiRequest(
        "/api/order",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            customer_id: CUSTOMER_ID,
            message: userMessage,
            history,
          }),
        },
        "NEARLY AI could not process your request."
      );
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          text: data.reply || "I couldn't find an answer for that request.",
        },
      ]);
      if (data.needs_approval && data.order_id && data.pending_order) {
        setPendingApproval({
          orderId: data.order_id,
          order: data.pending_order,
        });
        setApprovalError("");
      }
    } catch (error) {
      setChatError(error.message || "NEARLY AI could not process your request.");
    } finally {
      orderRequestInProgress.current = false;
      setChatLoading(false);
    }
  };

  const approvePendingOrder = async () => {
    if (!pendingApproval || orderRequestInProgress.current) return;

    orderRequestInProgress.current = true;
    setApprovalError("");
    setChatLoading(true);
    try {
      const data = await apiRequest(
        `/api/order/${encodeURIComponent(pendingApproval.orderId)}/confirm`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ customer_approved: true }),
        },
        "Could not confirm your order."
      );
      if (data.approved !== true || data.order?.status !== "AWAITING_SHOPKEEPER") {
        throw new Error(data.error || "The backend did not record customer approval.");
      }

      const order = data.order || {};
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          text: `Your approval for order ${order.id || pendingApproval.orderId} is recorded. It is awaiting shopkeeper acceptance. Stock and rewards will only be updated after acceptance.`,
        },
      ]);
      setTrackedOrderIds((current) =>
        current.includes(pendingApproval.orderId)
          ? current
          : [...current, pendingApproval.orderId]
      );
      setPendingApproval(null);
    } catch (error) {
      setApprovalError(error.message || "Could not confirm your order.");
    } finally {
      orderRequestInProgress.current = false;
      setChatLoading(false);
    }
  };

  const cancelPendingOrder = () => {
    if (orderRequestInProgress.current) return;
    setPendingApproval(null);
    setApprovalError("");
    setMessages((current) => [
      ...current,
      {
        role: "assistant",
        text: "The draft was left unconfirmed. It remains pending in the store.",
      },
    ]);
  };

  // Add product to cart
  const handleAdd = (product) => {
    addToCart(product);

    setAddedItems((current) => [
      ...current,
      product.id,
    ]);

    setTimeout(() => {
      setAddedItems((current) =>
        current.filter((id) => id !== product.id)
      );
    }, 1200);
  };

  const quickPrompts = [
    "I need breakfast essentials",
    "Show me snacks",
    "Help me find daily groceries",
  ];

  return (
    <main className="min-h-screen bg-[#F4F0E6] text-[#25291F]">

      {/* PAGE HEADER */}
      <header className="flex items-center justify-between border-b border-[#DED7C8] px-5 py-5 md:px-10">

        <div>
          <h1 className="font-serif text-3xl font-bold tracking-tight text-[#2C361D]">
            NEARLY<span className="text-[#965132]">.</span>
          </h1>

          <p className="mt-1 text-[10px] tracking-[0.2em] text-[#97916D]">
            GOOD THINGS, CLOSER TO HOME.
          </p>
        </div>

        <div className="flex items-center gap-3">

          <div className="hidden items-center gap-2 rounded-full border border-[#D8D0C0] px-3 py-2 sm:flex">
            <Sparkles size={15} className="text-[#965132]" />
            <span className="text-xs font-semibold">
              AI SHOPPING
            </span>
          </div>

          {/* CLOSE BUTTON */}
          <button
            onClick={() => navigate("/")}
            title="Back to homepage"
            aria-label="Close NEARLY AI and return home"
            className="flex h-10 w-10 items-center justify-center rounded-full bg-[#2C361D] text-white shadow-md transition-all duration-300 hover:rotate-90 hover:bg-[#965132]"
          >
            <X size={20} />
          </button>

        </div>
      </header>

      {/* MAIN SPLIT SCREEN */}
      <section className="grid min-h-[calc(100vh-85px)] grid-cols-1 lg:grid-cols-2">

        {/* LEFT: PRODUCTS */}
        <div className="border-b border-[#DED7C8] px-5 py-8 md:px-10 lg:border-b-0 lg:border-r">

          <div className="mb-7">

            <p className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-[#965132]">
              The neighbourhood store
            </p>

            <h2 className="font-serif text-4xl leading-tight text-[#2C361D] md:text-5xl">
              Your everyday
              <br />
              essentials.
            </h2>

            <p className="mt-3 max-w-md text-sm leading-6 text-[#777568]">
              Browse your favourites or tell NEARLY AI what you need.
              Shopping made closer, simpler and smarter.
            </p>

          </div>

          {/* CATEGORIES */}
          <div className="mb-6 flex gap-2 overflow-x-auto pb-2">

            {categories.map((category) => (
              <button
                key={category}
                onClick={() => setSelectedCategory(category)}
                className={`shrink-0 rounded-full border px-4 py-2 text-xs transition ${
                  selectedCategory === category
                    ? "border-[#2C361D] bg-[#2C361D] text-white"
                    : "border-[#D8D0C0] text-[#5C5B50] hover:border-[#2C361D]"
                }`}
              >
                {category}
              </button>
            ))}

          </div>

          {/* PRODUCT GRID */}
          {catalogLoading ? (
            <p className="py-10 text-center text-sm text-[#777568]">
              Loading live store products...
            </p>
          ) : catalogError ? (
            <div className="py-10 text-center">
              <p className="text-sm text-[#965132]">{catalogError}</p>
              <button
                onClick={() => setCatalogRefresh((current) => current + 1)}
                className="mt-3 text-xs underline"
              >
                Try again
              </button>
            </div>
          ) : filteredProducts.length > 0 ? (
            <div className="grid grid-cols-2 gap-4 xl:grid-cols-3">

              {filteredProducts.map((product) => (
                <article
                  key={product.id}
                  className="group overflow-hidden rounded-xl border border-[#E4DDCF] bg-[#FAF8F2] transition duration-300 hover:-translate-y-1 hover:shadow-lg"
                >

                  <div className="relative flex aspect-square items-center justify-center overflow-hidden bg-[#EAE5D9]">

                    {product.image ? (
                      <img
                        src={product.image}
                        alt={product.name}
                        className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                      />
                    ) : (
                      <ShoppingBag
                        size={38}
                        strokeWidth={1}
                        className="text-[#97916D]"
                      />
                    )}

                  </div>

                  <div className="p-3">

                    <p className="text-[10px] uppercase tracking-wider text-[#97916D]">
                      {product.category}
                    </p>

                    <h3 className="mt-1 min-h-10 text-sm font-semibold text-[#2C361D]">
                      {product.name}
                    </h3>

                    <div className="mt-3 flex items-center justify-between gap-2">

                      <div>
                        <p className="font-semibold text-[#2C361D]">
                          ₹{product.price}
                        </p>

                        {product.stock > 0 && product.stock <= 5 && (
                          <p className="text-[10px] text-[#965132]">
                            Only {product.stock} left
                          </p>
                        )}
                      </div>

                      <button
                        onClick={() => handleAdd(product)}
                        disabled={product.stock <= 0}
                        className="flex h-9 w-9 items-center justify-center rounded-full bg-[#2C361D] text-white transition hover:bg-[#965132] disabled:cursor-not-allowed disabled:opacity-40"
                        aria-label={`Add ${product.name} to cart`}
                      >
                        {addedItems.includes(product.id) ? (
                          <Check size={16} />
                        ) : (
                          <Plus size={17} />
                        )}
                      </button>

                    </div>
                  </div>

                </article>
              ))}
            </div>
          ) : (
            <p className="py-10 text-center text-sm text-[#777568]">
              No products in this category yet.
            </p>
          )}

        </div>

        {/* RIGHT: AI CHAT */}
        <div className="flex min-h-[650px] flex-col bg-[#2C361D] text-[#F4F0E6] lg:sticky lg:top-0 lg:h-screen">

          {/* CHAT HEADER */}
          <div className="flex items-center justify-between border-b border-white/10 px-5 py-5 md:px-8">

            <div className="flex items-center gap-3">

              <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[#465239]">
                <Bot size={22} className="text-[#CDB694]" />
              </div>

              <div>
                <h2 className="font-serif text-xl">
                  NEARLY Assistant
                </h2>

                <p className="mt-1 flex items-center gap-2 text-[11px] text-[#CDB694]">
                  <span className="h-2 w-2 rounded-full bg-[#A9B98A]" />
                  Your shopping companion
                </p>
              </div>

            </div>

            <Sparkles size={20} className="text-[#CDB694]" />

          </div>

          {/* CHAT MESSAGES */}
          <div className="flex-1 space-y-5 overflow-y-auto px-5 py-7 md:px-8">

            <div className="text-center">
              <span className="rounded-full border border-white/10 px-3 py-1 text-[10px] tracking-widest text-[#CDB694]">
                YOUR PERSONAL SHOPPING SPACE
              </span>
            </div>

            {messages.map((item, index) => (
              <div
                key={index}
                className={`flex ${
                  item.role === "user"
                    ? "justify-end"
                    : "justify-start"
                }`}
              >

                {item.role === "assistant" && (
                  <div className="mr-2 mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#465239]">
                    <Sparkles size={14} className="text-[#CDB694]" />
                  </div>
                )}

                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-6 ${
                    item.role === "user"
                      ? "rounded-br-sm bg-[#CDB694] text-[#25291F]"
                      : "rounded-bl-sm bg-[#414B34] text-[#F4F0E6]"
                  }`}
                >
                  {item.text}
                </div>

              </div>
            ))}

            {chatError && (
              <p role="alert" className="rounded-xl bg-red-900/40 p-3 text-sm text-red-100">
                {chatError}
              </p>
            )}

            {chatLoading && (
              <p className="text-xs text-[#CDB694]">NEARLY is working on your request...</p>
            )}

            {pendingApproval && (
              <div className="rounded-2xl border border-white/15 bg-[#414B34] p-4">
                <p className="text-xs font-semibold uppercase tracking-wider text-[#CDB694]">
                  Pending bill · {pendingApproval.orderId}
                </p>
                <div className="mt-3 space-y-2">
                  {(pendingApproval.order.items || []).map((item) => (
                    <div
                      key={`${item.product_id}-${item.product_name}`}
                      className="flex justify-between gap-3 text-xs"
                    >
                      <span>
                        {item.quantity} × {item.product_name}
                      </span>
                      <span>
                        ₹{Number(item.line_total ?? item.quantity * item.unit_price).toFixed(2)}
                      </span>
                    </div>
                  ))}
                </div>
                <p className="mt-3 flex justify-between border-t border-white/10 pt-3 text-sm font-semibold">
                  <span>Final bill</span>
                  <span>₹{Number(pendingApproval.order.total || 0).toFixed(2)}</span>
                </p>
                <p className="mt-3 text-xs leading-5 text-[#D0CEBF]">
                  Customer approval sends this order to the shopkeeper for a
                  decision. Stock and rewards change only after acceptance.
                </p>
                {approvalError && (
                  <p role="alert" className="mt-3 text-xs text-red-200">
                    {approvalError}
                  </p>
                )}
                <div className="mt-4 grid grid-cols-2 gap-2">
                  <button
                    onClick={cancelPendingOrder}
                    disabled={chatLoading}
                    className="rounded-full border border-white/20 px-3 py-2 text-xs disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={approvePendingOrder}
                    disabled={chatLoading}
                    className="rounded-full bg-[#CDB694] px-3 py-2 text-xs font-semibold text-[#25291F] disabled:opacity-50"
                  >
                    {chatLoading ? "Confirming..." : "Approve order"}
                  </button>
                </div>
              </div>
            )}

            {/* QUICK PROMPTS */}
            {messages.length === 1 && (
              <div className="pt-5">

                <p className="mb-3 text-xs text-[#CDB694]">
                  NOT SURE WHERE TO START?
                </p>

                <div className="space-y-2">

                  {quickPrompts.map((prompt) => (
                    <button
                      key={prompt}
                      onClick={() => setMessage(prompt)}
                      className="flex w-full items-center justify-between rounded-xl border border-white/15 px-4 py-3 text-left text-xs transition hover:border-[#CDB694] hover:bg-white/5"
                    >
                      {prompt}

                      <ArrowRight
                        size={14}
                        className="text-[#CDB694]"
                      />
                    </button>
                  ))}

                </div>
              </div>
            )}

          </div>

          {/* CHAT INPUT */}
          <div className="border-t border-white/10 p-5 md:px-8">

            <form
              onSubmit={(event) => {
                event.preventDefault();
                sendMessage();
              }}
              className="flex items-center gap-2 rounded-full border border-white/20 bg-[#414B34] p-2 pl-5"
            >

              <input
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder="Tell me what you need..."
                disabled={chatLoading || Boolean(pendingApproval)}
                className="min-w-0 flex-1 bg-transparent text-sm text-white outline-none placeholder:text-[#B5B5A7]"
              />

              <button
                type="submit"
                disabled={!message.trim() || chatLoading || Boolean(pendingApproval)}
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#CDB694] text-[#25291F] transition hover:bg-white disabled:opacity-40"
                aria-label="Send message"
              >
                <ArrowUp size={19} />
              </button>

            </form>

            <p className="mt-3 text-center text-[10px] text-[#B5B5A7]">
              NEARLY makes everyday shopping feel closer.
            </p>

          </div>

        </div>
      </section>
    </main>
  );
}
