
import { motion } from "framer-motion";
import { Plus, Minus, Flame, Package } from "lucide-react";

// Minimal custom SVG cursor generator
function makeCursor(drawing, color = "#2C361D") {
  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" width="44" height="44" viewBox="0 0 44 44">
      <circle cx="22" cy="22" r="19" fill="#F4F0E6" stroke="${color}" stroke-width="1.8"/>
      <g fill="none" stroke="${color}" stroke-width="2"
        stroke-linecap="round" stroke-linejoin="round">
        ${drawing}
      </g>
    </svg>
  `;

  return `url("data:image/svg+xml,${encodeURIComponent(svg)}") 22 22, auto`;
}

// Category-specific line-art designs
const categoryCursors = {
  Dairy: makeCursor(`
    <path d="M22 10 C19 16 14 21 14 26 A8 8 0 0 0 30 26 C30 21 25 16 22 10Z"/>
    <path d="M19 27 C19 30 21 31 23 31"/>
  `, "#64889A"),

  Fresh: makeCursor(`
    <path d="M12 29 C13 15 23 11 33 12 C32 23 26 32 12 29Z"/>
    <path d="M12 29 C19 24 24 20 31 14"/>
    <path d="M21 23 L20 17"/>
    <path d="M25 20 L30 21"/>
  `, "#617B43"),

  Snacks: makeCursor(`
    <circle cx="22" cy="22" r="11"/>
    <circle cx="18" cy="17" r="1" fill="${"#965132"}" stroke="none"/>
    <circle cx="26" cy="19" r="1" fill="${"#965132"}" stroke="none"/>
    <circle cx="21" cy="25" r="1" fill="${"#965132"}" stroke="none"/>
    <circle cx="27" cy="27" r="1" fill="${"#965132"}" stroke="none"/>
    <path d="M14 14 L17 12 M29 12 L32 15"/>
  `, "#965132"),

  "Instant Food": makeCursor(`
    <path d="M11 24 Q22 34 33 24"/>
    <path d="M11 24 L33 24"/>
    <path d="M15 22 C13 17 20 17 17 12"/>
    <path d="M21 22 C19 17 26 17 23 11"/>
    <path d="M27 22 C25 18 31 17 29 13"/>
    <path d="M16 29 L28 29"/>
  `, "#B16A42"),

  Staples: makeCursor(`
    <path d="M22 33 L22 11"/>
    <path d="M22 17 Q14 12 14 17 Q17 21 22 21"/>
    <path d="M22 23 Q30 17 30 22 Q27 26 22 27"/>
    <path d="M22 28 Q15 23 15 28 Q18 32 22 32"/>
    <path d="M22 14 Q28 9 29 14 Q27 18 22 18"/>
  `, "#A18B56"),

  Beverages: makeCursor(`
    <path d="M14 17 L30 17 L28 32 L16 32Z"/>
    <path d="M17 17 Q22 12 27 17"/>
    <path d="M22 12 L26 8"/>
    <path d="M19 22 L25 22"/>
    <path d="M19 26 L25 26"/>
  `, "#79543B"),

  default: makeCursor(`
    <path d="M14 12 L30 12 L32 31 L12 31Z"/>
    <path d="M18 12 L18 8 L26 8 L26 12"/>
    <path d="M18 20 L26 20"/>
  `),
};

// Custom shopping cart cursor for Add to Bag
const cartCursor = makeCursor(`
  <path d="M10 13 L14 13 L17 27 L30 27 L33 17 L16 17"/>
  <circle cx="19" cy="32" r="1.8" fill="#965132" stroke="none"/>
  <circle cx="29" cy="32" r="1.8" fill="#965132" stroke="none"/>
`, "#965132");

export default function ProductCard({
  product,
  quantity = 0,
  onAdd,
  onUpdate,
}) {
  const cursor =
    categoryCursors[product.category] || categoryCursors.default;

  const discount =
    product.mrp > product.price
      ? Math.round(
          ((product.mrp - product.price) / product.mrp) * 100
        )
      : 0;

  const isOutOfStock = product.stock <= 0;
  const isLowStock = product.stock > 0 && product.stock <= 5;

  return (
    <motion.article
      className="product-card group relative overflow-hidden rounded-2xl border border-[#e7dfd0] bg-[#fffdf8]"
      initial={{ opacity: 0, y: 22 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: false, amount: 0.15 }}
      transition={{ duration: 0.5, ease: "easeOut" }}
      style={{ cursor }}
    >
      <div className="relative flex h-52 items-center justify-center overflow-hidden bg-[#f0eadf]">
        {product.image ? (
          <img
            src={product.image}
            alt={product.name}
            className="product-image h-full w-full object-cover"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center">
            <Package
              size={58}
              className="text-[#97916D]"
              strokeWidth={1.2}
            />
          </div>
        )}

        {discount > 0 && (
          <span className="absolute left-3 top-3 rounded-full bg-[#965132] px-3 py-1 text-xs font-bold text-white">
            {discount}% OFF
          </span>
        )}

        {product.popular && (
          <span className="absolute right-3 top-3 flex items-center gap-1 rounded-full bg-[#2C361D] px-2.5 py-1 text-xs font-semibold text-[#F4F0E6]">
            <Flame size={12} />
            Popular
          </span>
        )}

        {isOutOfStock && (
          <div className="absolute inset-0 flex items-center justify-center bg-black/45">
            <span className="rounded-full bg-white px-4 py-2 text-sm font-bold text-[#965132]">
              Out of stock
            </span>
          </div>
        )}
      </div>

      <div className="p-4">
        <p className="mb-1 text-xs font-medium uppercase tracking-wider text-[#97916D]">
          {product.category}
        </p>

        <h3 className="mb-1 line-clamp-1 text-lg font-semibold text-[#25291F]">
          {product.name}
        </h3>

        <p className="mb-4 text-xs text-[#97916D]">
          {product.unit}
        </p>

        <div className="flex items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xl font-bold text-[#2C361D]">
                ₹{product.price}
              </span>

              {product.mrp > product.price && (
                <span className="text-sm text-gray-400 line-through">
                  ₹{product.mrp}
                </span>
              )}
            </div>

            {isLowStock && (
              <p className="mt-1 text-xs font-medium text-[#965132]">
                Only {product.stock} left
              </p>
            )}
          </div>

          {!quantity ? (
            <button
              type="button"
              disabled={isOutOfStock}
              onClick={onAdd}
              style={{
                cursor: isOutOfStock ? "not-allowed" : cartCursor,
              }}
              className="flex items-center gap-2 rounded-xl bg-[#2C361D] px-4 py-2.5 text-sm font-semibold text-white transition-all duration-200 hover:bg-[#965132] disabled:opacity-40"
            >
              <Plus size={16} />
              ADD
            </button>
          ) : (
            <div className="flex items-center gap-3 rounded-xl bg-[#2C361D] px-2 py-2 text-white">
              <button
                type="button"
                aria-label="Decrease quantity"
                onClick={() => onUpdate(quantity - 1)}
                className="rounded-lg p-1 transition hover:bg-white/15"
              >
                <Minus size={15} />
              </button>

              <span className="min-w-4 text-center text-sm font-bold">
                {quantity}
              </span>

              <button
                type="button"
                aria-label="Increase quantity"
                disabled={quantity >= product.stock}
                onClick={() => onUpdate(quantity + 1)}
                className="rounded-lg p-1 transition hover:bg-white/15"
              >
                <Plus size={15} />
              </button>
            </div>
          )}
        </div>
      </div>
    </motion.article>
  );
}
