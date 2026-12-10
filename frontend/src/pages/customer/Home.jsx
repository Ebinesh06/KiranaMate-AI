import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Check,
  Search,
  ShoppingBag,
  Menu,
  X,
  Plus,
  Minus,
  ArrowRight,
  Sparkles,
  Trash2,
  Leaf,
  Truck,
  ShieldCheck,
  Heart,
} from "lucide-react";

import { useCart } from "../../context/CartContext";
import {
  API_BASE_URL,
  apiRequest,
  mapInventoryProduct,
} from "../../api";

import BrandLogo from "../../components/common/BrandLogo";
import ProductCard from "../../components/customer/ProductCard";
import AnimatedHeadline from "../../components/customer/AnimatedHeadline";
import PromoBanner from "../../components/customer/PromoBanner";
import FloatingShopkeeper from "../../components/customer/FloatingShopkeeper";

const CUSTOMER_ID = "C001";

function formatCurrency(amount) {
  return `₹${Number(amount || 0).toFixed(2)}`;
}

export default function Home() {
  const {
    cart,
    addToCart,
    updateQuantity,
    clearCart,
    totalItems,
    totalPrice,
  } = useCart();

  const [catalog, setCatalog] = useState([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState("");
  const [catalogRefresh, setCatalogRefresh] = useState(0);
  const [searchTerm, setSearchTerm] = useState("");
  const [activeCategory, setActiveCategory] = useState("All");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);
  const [toast, setToast] = useState("");
  const [checkoutRequest, setCheckoutRequest] = useState("");
  const [checkoutError, setCheckoutError] = useState("");
  const [checkoutStep, setCheckoutStep] = useState("cart");
  const [pendingOrderInfo, setPendingOrderInfo] = useState(null);
  const [pendingCartKey, setPendingCartKey] = useState("");
  const [orderSuccess, setOrderSuccess] = useState(null);
  const [orderStatusError, setOrderStatusError] = useState("");
  const checkoutInProgress = useRef(false);

  useEffect(() => {
    const controller = new AbortController();

    async function loadCatalog() {
      setCatalogLoading(true);
      setCatalogError("");

      try {
        const data = await apiRequest(
          "/api/inventory",
          { signal: controller.signal },
          "Could not load the store inventory."
        );
        if (!Array.isArray(data.products)) {
          throw new Error("The inventory response did not contain products.");
        }

        setCatalog(data.products.map(mapInventoryProduct));
      } catch (error) {
        if (!controller.signal.aborted) {
          setCatalogError(
            error.message || `Could not connect to ${API_BASE_URL}.`
          );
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
    const orderId = orderSuccess?.orderId;
    if (!orderId || ["CONFIRMED", "REJECTED"].includes(orderSuccess.status)) {
      return undefined;
    }

    let active = true;
    let fetching = false;
    const refreshStatus = async () => {
      if (fetching) return;
      fetching = true;
      try {
        const data = await apiRequest(
          `/api/order/${encodeURIComponent(orderId)}`,
          { cache: "no-store" },
          "Could not refresh order status."
        );
        const status = data.order?.status;
        if (active && status) {
          setOrderSuccess((current) =>
            current?.orderId === orderId && current.status !== status
              ? { ...current, status }
              : current
          );
          setOrderStatusError("");
        }
      } catch (error) {
        if (active) {
          setOrderStatusError(error.message || "Could not refresh order status.");
        }
      } finally {
        fetching = false;
      }
    };

    void refreshStatus();
    const intervalId = window.setInterval(refreshStatus, 5000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [orderSuccess?.orderId, orderSuccess?.status]);

  const categories = [
    "All",
    ...new Set(catalog.map((product) => product.category)),
  ];

  const filteredProducts = useMemo(() => {
    return catalog.filter((product) => {
      const matchesCategory =
        activeCategory === "All" ||
        product.category === activeCategory;

      const matchesSearch =
        product.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        product.category.toLowerCase().includes(searchTerm.toLowerCase());

      return matchesCategory && matchesSearch;
    });
  }, [activeCategory, catalog, searchTerm]);

  const cartKey = JSON.stringify(
    cart.map((item) => [item.id, item.quantity])
  );

  const showToast = (message) => {
    setToast(message);

    window.setTimeout(() => {
      setToast("");
    }, 2500);
  };

  const handleAddToCart = (product) => {
    addToCart(product);
    showToast(`${product.name} added to your bag`);
  };

  const handleQuantityChange = (id, quantity) => {
    updateQuantity(id, quantity);
  };

  const handleContinueCheckout = async () => {
    if (!cart.length || checkoutInProgress.current) return;

    setCheckoutError("");
    if (pendingOrderInfo && pendingCartKey === cartKey) {
      setCheckoutStep("review");
      return;
    }

    checkoutInProgress.current = true;
    setCheckoutRequest("creating");

    try {
      const data = await apiRequest(
        "/api/order",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
          customer_id: CUSTOMER_ID,
          items: cart.map((item) => ({
            product_id: item.id,
            quantity: item.quantity,
          })),
          }),
        },
        "Could not create your pending order."
      );
      if (!data.needs_approval || !data.order_id || !data.pending_order) {
        throw new Error("The backend did not return a pending bill to review.");
      }

      setPendingOrderInfo({
        order_id: data.order_id,
        pending_order: data.pending_order,
      });
      setPendingCartKey(cartKey);
      setCheckoutStep("review");
    } catch (error) {
      setCheckoutError(error.message || "Could not create your pending order.");
    } finally {
      checkoutInProgress.current = false;
      setCheckoutRequest("");
    }
  };

  const handleApproveOrder = async () => {
    if (!pendingOrderInfo || checkoutInProgress.current) return;

    checkoutInProgress.current = true;
    setCheckoutRequest("confirming");
    setCheckoutError("");

    try {
      const data = await apiRequest(
        `/api/order/${encodeURIComponent(pendingOrderInfo.order_id)}/confirm`,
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

      const confirmedOrder = data.order || {};
      setOrderSuccess({
        orderId: confirmedOrder.id || pendingOrderInfo.order_id,
        total: confirmedOrder.total ?? pendingOrderInfo.pending_order.total,
        status: confirmedOrder.status || "AWAITING_SHOPKEEPER",
      });
      setOrderStatusError("");
      clearCart();
      setPendingOrderInfo(null);
      setPendingCartKey("");
      setCheckoutStep("success");
      setCatalogRefresh((current) => current + 1);
    } catch (error) {
      setCheckoutError(
        `${error.message || "Could not confirm your order."} Your bag is unchanged.`
      );
    } finally {
      checkoutInProgress.current = false;
      setCheckoutRequest("");
    }
  };

  const handleCancelOrderReview = () => {
    setCheckoutError("");
    setCheckoutStep("cart");
  };

  const handleCloseOrderSuccess = () => {
    setOrderSuccess(null);
    setCheckoutStep("cart");
    setCartOpen(false);
  };

  const scrollToProducts = () => {
    document.getElementById("products")?.scrollIntoView({
      behavior: "smooth",
    });

    setMobileMenuOpen(false);
  };

  return (
    <div className="min-h-screen bg-[#F4F0E6] text-[#25291F]">

      {/* ANNOUNCEMENT BAR */}
      <div className="bg-[#2C361D] px-4 py-2 text-center text-xs tracking-wide text-[#F4F0E6]">
        <span className="font-medium">
          Good things, closer to home.
        </span>
        <span className="hidden sm:inline">
          {" "}— Your neighbourhood store, reimagined.
        </span>
      </div>

      {/* NAVBAR */}
      <header className="sticky top-0 z-40 border-b border-[#CDB694]/40 bg-[#F4F0E6]/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4 lg:px-8">

          <Link to="/" onClick={() => window.scrollTo(0, 0)}>
            <BrandLogo />
          </Link>

          {/* DESKTOP NAVIGATION */}
          <nav className="hidden items-center gap-8 md:flex">
            <button
              onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
              className="text-sm transition hover:text-[#965132]"
            >
              Home
            </button>

            <button
              onClick={scrollToProducts}
              className="text-sm transition hover:text-[#965132]"
            >
              Shop
            </button>

            <Link
              to="/ai-shopping"
              className="flex items-center gap-2 text-sm transition hover:text-[#965132]"
            >
              <Sparkles size={15} />
              NEARLY AI
            </Link>

            <Link
              to="/login"
              className="text-sm transition hover:text-[#965132]"
            >
              Login
            </Link>
          </nav>

          {/* RIGHT ACTIONS */}
          <div className="flex items-center gap-3">

            <button
              onClick={() => setCartOpen(true)}
              className="relative flex items-center gap-2 rounded-full border border-[#CDB694] px-4 py-2 transition hover:bg-[#2C361D] hover:text-white"
            >
              <ShoppingBag size={18} />
              <span className="hidden text-sm sm:inline">Bag</span>

              {totalItems > 0 && (
                <span className="absolute -right-2 -top-2 flex h-5 w-5 items-center justify-center rounded-full bg-[#965132] text-[10px] font-semibold text-white">
                  {totalItems}
                </span>
              )}
            </button>

            <button
              className="rounded-full p-2 md:hidden"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              aria-label="Toggle menu"
            >
              {mobileMenuOpen ? <X size={22} /> : <Menu size={22} />}
            </button>
          </div>
        </div>

        {/* MOBILE MENU */}
        {mobileMenuOpen && (
          <div className="border-t border-[#CDB694]/40 bg-[#F4F0E6] px-6 py-5 md:hidden">
            <nav className="flex flex-col gap-5">
              <Link
                to="/"
                onClick={() => setMobileMenuOpen(false)}
                className="text-sm"
              >
                Home
              </Link>

              <button
                onClick={scrollToProducts}
                className="text-left text-sm"
              >
                Shop Products
              </button>

              <Link
                to="/ai-shopping"
                onClick={() => setMobileMenuOpen(false)}
                className="flex items-center gap-2 text-sm"
              >
                <Sparkles size={16} />
                NEARLY AI Shopping
              </Link>

              <Link
                to="/login"
                onClick={() => setMobileMenuOpen(false)}
                className="text-sm"
              >
                Login
              </Link>
            </nav>
          </div>
        )}
      </header>

      {/* DELIVERY STRIP */}
      <div className="flex items-center justify-center gap-2 bg-[#CDB694]/30 px-4 py-2 text-center text-xs text-[#2C361D]">
        <Truck size={15} />
        <span>Everyday essentials from stores around your neighbourhood.</span>
      </div>

      {/* HERO SECTION */}
      <section className="relative overflow-hidden px-5 py-20 sm:py-28 lg:px-8">
        <div className="mx-auto grid max-w-7xl items-center gap-12 md:grid-cols-2">

          <div className="relative z-10">
            <p className="mb-5 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.25em] text-[#965132]">
              <span className="h-px w-8 bg-[#965132]" />
              Your neighbourhood, your store
            </p>

            <h1 className="max-w-xl font-serif text-5xl leading-[1.12] tracking-tight text-[#2C361D] sm:text-6xl lg:text-7xl">
              Good things,
              <br />
              <span className="italic text-[#965132]">
                closer to home.
              </span>
            </h1>

            <p className="mt-7 max-w-md text-base leading-7 text-[#666653]">
              Discover everyday essentials from the stores around you.
              Shop local, shop thoughtfully, and make every purchase
              feel closer.
            </p>

            <div className="mt-9 flex flex-wrap gap-4">
              <button
                onClick={scrollToProducts}
                className="flex items-center gap-3 rounded-full bg-[#2C361D] px-7 py-4 text-sm font-medium text-white transition hover:bg-[#965132]"
              >
                Explore products
                <ArrowRight size={17} />
              </button>

              <Link
                to="/ai-shopping"
                className="flex items-center gap-2 rounded-full border border-[#2C361D]/30 px-7 py-4 text-sm transition hover:bg-[#CDB694]/30"
              >
                <Sparkles size={16} />
                Ask NEARLY AI
              </Link>
            </div>

            <div className="mt-12 flex flex-wrap gap-7">
              <div>
                <p className="font-serif text-2xl text-[#2C361D]">
                  Local
                </p>
                <p className="mt-1 text-xs text-[#777766]">
                  Neighbourhood stores
                </p>
              </div>

              <div className="h-10 w-px bg-[#CDB694]" />

              <div>
                <p className="font-serif text-2xl text-[#2C361D]">
                  Simple
                </p>
                <p className="mt-1 text-xs text-[#777766]">
                  Easy shopping
                </p>
              </div>

              <div className="h-10 w-px bg-[#CDB694]" />

              <div>
                <p className="font-serif text-2xl text-[#2C361D]">
                  Nearby
                </p>
                <p className="mt-1 text-xs text-[#777766]">
                  Everyday essentials
                </p>
              </div>
            </div>
          </div>

          {/* HERO IMAGE */}
          <div className="relative">
            <div className="absolute -right-5 -top-5 h-32 w-32 rounded-full bg-[#CDB694]/40 blur-2xl" />

            <div className="relative overflow-hidden rounded-[2rem]">
              <img
                src="https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=1200&q=85"
                alt="Fresh produce in a neighbourhood grocery store"
                className="h-[380px] w-full object-cover sm:h-[500px]"
              />

              <div className="absolute bottom-5 left-5 right-5 rounded-2xl bg-[#F4F0E6]/90 p-5 backdrop-blur-md">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-serif text-xl text-[#2C361D]">
                      Shop closer.
                    </p>
                    <p className="mt-1 text-xs text-[#666653]">
                      Support the stores around you.
                    </p>
                  </div>

                  <div className="rounded-full bg-[#2C361D] p-3 text-white">
                    <Heart size={20} />
                  </div>
                </div>
              </div>
            </div>
          </div>

        </div>
      </section>

      {/* ANIMATED HEADLINE */}
      <AnimatedHeadline />

      {/* PROMOTIONAL BANNER */}
      <section className="px-5 py-10 lg:px-8">
        <div className="mx-auto max-w-7xl">
          <PromoBanner />
        </div>
      </section>

      {/* PRODUCTS SECTION */}
      <section id="products" className="scroll-mt-24 px-5 py-20 lg:px-8">
        <div className="mx-auto max-w-7xl">

          <div className="mb-10 flex flex-col justify-between gap-6 md:flex-row md:items-end">
            <div>
              <p className="mb-3 text-xs font-semibold uppercase tracking-[0.25em] text-[#965132]">
                The neighbourhood shelf
              </p>

              <h2 className="font-serif text-4xl text-[#2C361D] sm:text-5xl">
                Everyday favourites.
              </h2>

              <p className="mt-3 text-sm text-[#777766]">
                Little essentials that make everyday life easier.
              </p>
            </div>

            {/* SEARCH */}
            <div className="flex w-full items-center gap-3 rounded-full border border-[#CDB694] bg-white/50 px-5 py-3 md:max-w-xs">
              <Search size={18} className="text-[#777766]" />

              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search products..."
                className="w-full bg-transparent text-sm outline-none placeholder:text-[#999]"
              />

              {searchTerm && (
                <button
                  onClick={() => setSearchTerm("")}
                  aria-label="Clear search"
                >
                  <X size={16} />
                </button>
              )}
            </div>
          </div>

          {/* CATEGORY FILTERS */}
          <div className="mb-10 flex gap-3 overflow-x-auto pb-3">
            {categories.map((category) => (
              <button
                key={category}
                onClick={() => setActiveCategory(category)}
                className={`whitespace-nowrap rounded-full px-6 py-3 text-xs transition ${
                  activeCategory === category
                    ? "bg-[#2C361D] text-white"
                    : "border border-[#CDB694] text-[#555747] hover:bg-[#CDB694]/30"
                }`}
              >
                {category}
              </button>
            ))}
          </div>

          {/* PRODUCT GRID */}
          {catalogLoading ? (
            <div className="rounded-3xl border border-dashed border-[#CDB694] py-20 text-center text-sm text-[#777766]">
              Loading store products...
            </div>
          ) : catalogError ? (
            <div className="rounded-3xl border border-dashed border-[#CDB694] py-20 text-center">
              <p className="text-sm text-[#965132]">{catalogError}</p>
              <button
                onClick={() => setCatalogRefresh((current) => current + 1)}
                className="mt-5 text-sm font-medium text-[#2C361D] underline"
              >
                Try again
              </button>
            </div>
          ) : filteredProducts.length > 0 ? (
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-2 sm:gap-6 lg:grid-cols-4">
              {filteredProducts.map((product) => (
                <ProductCard
                  key={product.id}
                  product={product}
                  quantity={
                    cart.find((item) => item.id === product.id)?.quantity || 0
                  }
                  onAdd={() => handleAddToCart(product)}
                  onUpdate={(quantity) =>
                    handleQuantityChange(product.id, quantity)
                  }
                />
              ))}
            </div>
          ) : (
            <div className="rounded-3xl border border-dashed border-[#CDB694] py-20 text-center">
              <Search className="mx-auto mb-4 text-[#97916D]" size={30} />
              <h3 className="font-serif text-2xl text-[#2C361D]">
                No products found
              </h3>
              <p className="mt-2 text-sm text-[#777766]">
                Try another search or choose a different category.
              </p>

              <button
                onClick={() => {
                  setSearchTerm("");
                  setActiveCategory("All");
                }}
                className="mt-5 text-sm font-medium text-[#965132] underline"
              >
                Clear filters
              </button>
            </div>
          )}
        </div>
      </section>

      {/* NEARLY AI PROMO */}
      <section className="px-5 py-16 lg:px-8">
        <div className="mx-auto max-w-7xl overflow-hidden rounded-[2rem] bg-[#2C361D] px-7 py-14 text-[#F4F0E6] sm:px-14 lg:px-20">
          <div className="grid items-center gap-10 md:grid-cols-2">

            <div>
              <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-white/20 px-4 py-2 text-xs">
                <Sparkles size={14} />
                Meet your shopping assistant
              </div>

              <h2 className="max-w-lg font-serif text-4xl leading-tight sm:text-5xl">
                Shopping made
                <span className="italic text-[#CDB694]">
                  {" "}smarter.
                </span>
              </h2>

              <p className="mt-6 max-w-md text-sm leading-7 text-white/70">
                Not sure what to buy? Let NEARLY AI help you discover
                products, explore options, and make your shopping easier.
              </p>

              <Link
                to="/ai-shopping"
                className="mt-8 inline-flex items-center gap-3 rounded-full bg-[#F4F0E6] px-7 py-4 text-sm font-medium text-[#2C361D] transition hover:bg-[#CDB694]"
              >
                Start shopping with AI
                <ArrowRight size={17} />
              </Link>
            </div>

            <div className="flex justify-center">
              <div className="relative flex h-64 w-64 items-center justify-center rounded-full border border-white/20 sm:h-80 sm:w-80">
                <div className="absolute inset-5 rounded-full border border-white/20" />
                <div className="absolute inset-10 rounded-full border border-white/20" />

                <div className="flex h-28 w-28 items-center justify-center rounded-full bg-[#CDB694] text-[#2C361D] shadow-2xl sm:h-36 sm:w-36">
                  <Sparkles size={55} />
                </div>

                <div className="absolute right-8 top-10 rounded-full bg-[#965132] p-3">
                  <ShoppingBag size={20} />
                </div>

                <div className="absolute bottom-10 left-5 rounded-full bg-[#97916D] p-3">
                  <Heart size={20} />
                </div>
              </div>
            </div>

          </div>
        </div>
      </section>

      {/* WHY NEARLY */}
      <section className="px-5 py-20 lg:px-8">
        <div className="mx-auto max-w-7xl">

          <div className="mb-14 text-center">
            <p className="mb-3 text-xs font-semibold uppercase tracking-[0.25em] text-[#965132]">
              The NEARLY difference
            </p>

            <h2 className="font-serif text-4xl text-[#2C361D] sm:text-5xl">
              Closer feels better.
            </h2>
          </div>

          <div className="grid gap-10 sm:grid-cols-3">

            <div className="text-center">
              <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-[#CDB694]/30 text-[#2C361D]">
                <Leaf size={27} />
              </div>

              <h3 className="font-serif text-xl text-[#2C361D]">
                Shop local
              </h3>

              <p className="mx-auto mt-3 max-w-xs text-sm leading-6 text-[#777766]">
                Discover products from the stores that make your
                neighbourhood special.
              </p>
            </div>

            <div className="text-center">
              <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-[#CDB694]/30 text-[#2C361D]">
                <ShieldCheck size={27} />
              </div>

              <h3 className="font-serif text-xl text-[#2C361D]">
                Shop simply
              </h3>

              <p className="mx-auto mt-3 max-w-xs text-sm leading-6 text-[#777766]">
                Find your everyday essentials through a simple
                shopping experience.
              </p>
            </div>

            <div className="text-center">
              <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-[#CDB694]/30 text-[#2C361D]">
                <Sparkles size={27} />
              </div>

              <h3 className="font-serif text-xl text-[#2C361D]">
                Shop smarter
              </h3>

              <p className="mx-auto mt-3 max-w-xs text-sm leading-6 text-[#777766]">
                Get help discovering products with the NEARLY AI
                shopping assistant.
              </p>
            </div>

          </div>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="bg-[#25291F] px-5 py-14 text-[#F4F0E6] lg:px-8">
        <div className="mx-auto max-w-7xl">

          <div className="grid gap-12 border-b border-white/15 pb-12 md:grid-cols-3">

            <div>
              <div className="mb-5">
                <BrandLogo />
              </div>

              <p className="max-w-xs text-sm leading-7 text-white/60">
                Good things, closer to home. Bringing neighbourhood
                shopping into a simpler digital experience.
              </p>
            </div>

            <div>
              <h3 className="mb-5 font-serif text-xl">Explore</h3>

              <div className="flex flex-col gap-3 text-sm text-white/60">
                <Link to="/" className="transition hover:text-white">
                  Home
                </Link>

                <button
                  onClick={scrollToProducts}
                  className="text-left transition hover:text-white"
                >
                  Shop products
                </button>

                <Link
                  to="/ai-shopping"
                  className="text-left transition hover:text-white"
                >
                  NEARLY AI
                </Link>
              </div>
            </div>

            <div>
              <h3 className="mb-5 font-serif text-xl">Your account</h3>

              <div className="flex flex-col gap-3 text-sm text-white/60">
                <Link
                  to="/login"
                  className="transition hover:text-white"
                >
                  Login
                </Link>

                <Link
                  to="/shopkeeper"
                  className="transition hover:text-white"
                >
                  Shopkeeper dashboard
                </Link>
              </div>
            </div>

          </div>

          <div className="flex flex-col justify-between gap-4 pt-7 text-xs text-white/40 sm:flex-row">
            <p>© 2026 NEARLY. All rights reserved.</p>
            <p>Good things, closer to home.</p>
          </div>

        </div>
      </footer>

      {/* CART DRAWER OVERLAY */}
      {cartOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/40"
          onClick={() => setCartOpen(false)}
        >
          <div
            className="absolute right-0 top-0 flex h-full w-full max-w-md flex-col bg-[#F4F0E6] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >

            {/* CART HEADER */}
            <div className="flex items-center justify-between border-b border-[#CDB694] px-6 py-5">
              <div>
                <h2 className="font-serif text-2xl text-[#2C361D]">
                  Your bag
                </h2>

                <p className="mt-1 text-xs text-[#777766]">
                  {totalItems} item(s) in your bag
                </p>
              </div>

              <button
                onClick={() => setCartOpen(false)}
                className="rounded-full p-2 transition hover:bg-[#CDB694]/30"
                aria-label="Close cart"
              >
                <X size={22} />
              </button>
            </div>

            {/* CART ITEMS */}
            <div className="flex-1 overflow-y-auto px-6 py-5">

              {checkoutStep === "success" && orderSuccess ? (
                <div className="flex h-full flex-col items-center justify-center text-center">
                  <div className="mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-[#2C361D] text-white">
                    <Check size={30} />
                  </div>

                  <h3 className="font-serif text-2xl text-[#2C361D]">
                    {orderSuccess.status === "REJECTED"
                      ? "Order rejected"
                      : orderSuccess.status === "CONFIRMED"
                      ? "Order confirmed!"
                      : "Awaiting shopkeeper"}
                  </h3>
                  <p className="mt-2 text-sm text-[#777766]">
                    {orderSuccess.status === "REJECTED"
                      ? "The shopkeeper rejected this order. Your stock and rewards were not changed."
                      : orderSuccess.status === "CONFIRMED"
                      ? "The shopkeeper accepted your order. Thank you for shopping with NEARLY."
                      : "Your approval is recorded. The shopkeeper must accept the order before stock or rewards are updated."}
                  </p>
                  {orderStatusError && (
                    <p role="alert" className="mt-3 text-xs text-[#965132]">
                      {orderStatusError} Status will be checked again automatically.
                    </p>
                  )}

                  <div className="mt-6 w-full space-y-3 rounded-2xl border border-[#CDB694] bg-white/50 p-5 text-left">
                    <div className="flex justify-between gap-4 text-sm">
                      <span className="text-[#777766]">Order ID</span>
                      <span className="break-all text-right font-medium text-[#2C361D]">
                        {orderSuccess.orderId}
                      </span>
                    </div>
                    <div className="flex justify-between gap-4 text-sm">
                      <span className="text-[#777766]">Final amount</span>
                      <span className="font-semibold text-[#2C361D]">
                        {formatCurrency(orderSuccess.total)}
                      </span>
                    </div>
                    <div className="flex justify-between gap-4 text-sm">
                      <span className="text-[#777766]">Status</span>
                      <span className="font-semibold text-[#2C361D]">
                        {orderSuccess.status}
                      </span>
                    </div>
                  </div>
                </div>
              ) : checkoutStep === "review" && pendingOrderInfo ? (
                <div className="space-y-5">
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wider text-[#965132]">
                      Pending bill
                    </p>
                    <p className="mt-1 break-all text-sm font-medium text-[#2C361D]">
                      Order {pendingOrderInfo.order_id}
                    </p>
                    <p className="mt-3 text-sm leading-6 text-[#777766]">
                      Please review your bill. The order will be placed only
                      after you approve it.
                    </p>
                  </div>

                  <div className="space-y-4">
                    {(pendingOrderInfo.pending_order.items || []).map((item) => (
                      <div
                        key={`${item.product_id}-${item.product_name}`}
                        className="flex justify-between gap-4 border-b border-[#CDB694]/50 pb-4 text-sm"
                      >
                        <div>
                          <p className="font-medium text-[#2C361D]">
                            {item.product_name}
                          </p>
                          <p className="mt-1 text-xs text-[#777766]">
                            {item.quantity} × {formatCurrency(item.unit_price)}
                          </p>
                        </div>
                        <p className="font-semibold text-[#2C361D]">
                          {formatCurrency(
                            item.line_total ?? item.quantity * item.unit_price
                          )}
                        </p>
                      </div>
                    ))}
                  </div>

                  <p className="text-xs leading-5 text-[#777766]">
                    Cancel returns you to your bag. This draft remains pending
                    and will not be confirmed.
                  </p>
                </div>
              ) : cart.length === 0 ? (
                <div className="flex h-full flex-col items-center justify-center text-center">
                  <ShoppingBag
                    size={45}
                    className="mb-5 text-[#97916D]"
                  />

                  <h3 className="font-serif text-2xl text-[#2C361D]">
                    Your bag is empty
                  </h3>

                  <p className="mt-2 text-sm text-[#777766]">
                    Discover something you love.
                  </p>

                  <button
                    onClick={() => setCartOpen(false)}
                    className="mt-6 rounded-full bg-[#2C361D] px-6 py-3 text-sm text-white"
                  >
                    Continue shopping
                  </button>
                </div>
              ) : (
                <div className="space-y-5">
                  {cart.map((item) => (
                    <div
                      key={item.id}
                      className="flex gap-4 border-b border-[#CDB694]/50 pb-5"
                    >

                      {item.image ? (
                        <img
                          src={item.image}
                          alt={item.name}
                          className="h-24 w-24 rounded-xl bg-white object-cover"
                        />
                      ) : (
                        <div className="flex h-24 w-24 shrink-0 items-center justify-center rounded-xl bg-white text-[#97916D]">
                          <ShoppingBag size={26} />
                        </div>
                      )}

                      <div className="min-w-0 flex-1">
                        <h3 className="font-medium text-[#2C361D]">
                          {item.name}
                        </h3>

                        <p className="mt-1 text-sm text-[#777766]">
                          {formatCurrency(item.price)}
                        </p>

                        <div className="mt-3 flex items-center gap-3">
                          <button
                            onClick={() =>
                              handleQuantityChange(
                                item.id,
                                item.quantity - 1
                              )
                            }
                            className="rounded-full border border-[#CDB694] p-1"
                            aria-label="Decrease quantity"
                          >
                            <Minus size={13} />
                          </button>

                          <span className="text-sm">
                            {item.quantity}
                          </span>

                          <button
                            onClick={() =>
                              handleQuantityChange(
                                item.id,
                                item.quantity + 1
                              )
                            }
                            className="rounded-full border border-[#CDB694] p-1"
                            aria-label="Increase quantity"
                          >
                            <Plus size={13} />
                          </button>

                          <button
                            onClick={() =>
                              handleQuantityChange(item.id, 0)
                            }
                            className="ml-auto text-[#965132]"
                            aria-label="Remove item"
                          >
                            <Trash2 size={16} />
                          </button>
                        </div>
                      </div>

                      <p className="text-sm font-semibold text-[#2C361D]">
                        {formatCurrency(item.price * item.quantity)}
                      </p>

                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* CART TOTAL */}
            {checkoutStep === "review" && pendingOrderInfo ? (
              <div className="border-t border-[#CDB694] bg-white/40 px-6 py-6">
                <div className="space-y-3">
                  <div className="flex justify-between text-sm text-[#777766]">
                    <span>Subtotal</span>
                    <span>
                      {formatCurrency(pendingOrderInfo.pending_order.subtotal)}
                    </span>
                  </div>
                  {Number(pendingOrderInfo.pending_order.discount) > 0 && (
                    <div className="flex justify-between text-sm text-[#777766]">
                      <span>Discount</span>
                      <span>
                        -{formatCurrency(pendingOrderInfo.pending_order.discount)}
                      </span>
                    </div>
                  )}
                  <div className="flex justify-between border-t border-[#CDB694]/60 pt-3 font-semibold text-[#2C361D]">
                    <span>Final bill</span>
                    <span>
                      {formatCurrency(pendingOrderInfo.pending_order.total)}
                    </span>
                  </div>
                </div>

                {checkoutError && (
                  <p role="alert" className="mt-4 text-sm text-[#965132]">
                    {checkoutError}
                  </p>
                )}

                <div className="mt-5 grid grid-cols-2 gap-3">
                  <button
                    onClick={handleCancelOrderReview}
                    disabled={Boolean(checkoutRequest)}
                    className="rounded-full border border-[#2C361D]/30 py-3 text-sm font-medium text-[#2C361D] transition hover:bg-[#CDB694]/30 disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleApproveOrder}
                    disabled={Boolean(checkoutRequest)}
                    className="rounded-full bg-[#2C361D] py-3 text-sm font-medium text-white transition hover:bg-[#965132] disabled:cursor-wait disabled:opacity-60"
                  >
                    {checkoutRequest === "confirming"
                      ? "Confirming..."
                      : "Approve & place order"}
                  </button>
                </div>
              </div>
            ) : checkoutStep === "success" && orderSuccess ? (
              <div className="border-t border-[#CDB694] bg-white/40 px-6 py-6">
                <button
                  onClick={handleCloseOrderSuccess}
                  className="w-full rounded-full bg-[#2C361D] py-4 text-sm font-medium text-white transition hover:bg-[#965132]"
                >
                  Done
                </button>
              </div>
            ) : cart.length > 0 ? (
              <div className="border-t border-[#CDB694] bg-white/40 px-6 py-6">

                <div className="mb-4 flex justify-between">
                  <span className="text-sm text-[#777766]">
                    Estimated subtotal
                  </span>

                  <span className="font-semibold text-[#2C361D]">
                    {formatCurrency(totalPrice)}
                  </span>
                </div>

                <p className="mb-5 text-xs text-[#777766]">
                  Your final prices and stock will be checked by the store.
                </p>

                {checkoutError && (
                  <p role="alert" className="mb-4 text-sm text-[#965132]">
                    {checkoutError}
                  </p>
                )}

                <button
                  onClick={handleContinueCheckout}
                  disabled={Boolean(checkoutRequest)}
                  className="w-full rounded-full bg-[#2C361D] py-4 text-sm font-medium text-white transition hover:bg-[#965132] disabled:cursor-wait disabled:opacity-60"
                >
                  {checkoutRequest === "creating"
                    ? "Preparing your bill..."
                    : "Continue"}
                </button>
              </div>
            ) : null}

          </div>
        </div>
      )}

      {/* MOBILE CART BAR */}
      {totalItems > 0 && !cartOpen && (
        <button
          onClick={() => setCartOpen(true)}
          className="fixed bottom-4 left-4 right-4 z-30 flex items-center justify-between rounded-full bg-[#2C361D] px-6 py-4 text-white shadow-xl md:hidden"
        >
          <span className="flex items-center gap-2 text-sm">
            <ShoppingBag size={18} />
            {totalItems} item(s)
          </span>

          <span className="text-sm font-semibold">
            ₹{totalPrice} · View bag
          </span>
        </button>
      )}

      {/* TOAST NOTIFICATION */}
      {toast && (
        <div className="fixed bottom-6 left-1/2 z-[60] -translate-x-1/2 rounded-full bg-[#2C361D] px-6 py-3 text-center text-sm text-white shadow-xl">
          {toast}
        </div>
      )}

      {/* FLOATING SHOPKEEPER */}
      <FloatingShopkeeper />

    </div>
  );
}