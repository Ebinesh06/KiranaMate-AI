
import { motion } from "framer-motion";
import { ArrowUpRight, Sparkles } from "lucide-react";

export default function PromoBanner({ onShop }) {
  return (
    <section className="py-8">
      <motion.div
        initial={{ opacity: 0, y: 35 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, amount: 0.25 }}
        transition={{ duration: 0.7 }}
        className="relative overflow-hidden rounded-[28px] bg-[#965132] min-h-[290px] md:min-h-[340px] text-[#F4F0E6]"
      >
        {/* Decorative circles */}
        <div className="absolute -right-20 -top-28 w-80 h-80 rounded-full border border-white/15" />
        <div className="absolute right-10 -bottom-40 w-80 h-80 rounded-full border border-white/15" />

        <div className="relative z-10 grid md:grid-cols-[1.1fr_0.9fr] h-full min-h-[290px] md:min-h-[340px]">
          <div className="p-7 sm:p-10 md:p-12 flex flex-col justify-center">
            <div className="flex items-center gap-2 text-[#F1D6B7] text-[10px] uppercase tracking-[0.22em] font-bold">
              <Sparkles size={15} />
              A little something for you
            </div>

            <motion.h2
              initial={{ opacity: 0, y: 25 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: 0.15, duration: 0.7 }}
              className="editorial text-4xl sm:text-5xl md:text-6xl leading-[1.05] mt-5"
            >
              Your everyday
              <br />
              basket deserves
              <br />
              <span className="italic text-[#E8CDAA]">a little extra.</span>
            </motion.h2>

            <p className="text-sm text-white/75 mt-5 max-w-sm leading-6">
              Discover special savings on selected everyday essentials.
              Good choices, even better value.
            </p>

            <button
              onClick={onShop}
              className="mt-7 bg-[#F4F0E6] text-[#2C361D] rounded-full px-6 py-3.5 w-fit flex items-center gap-3 text-sm font-bold hover:bg-white hover:gap-5 transition-all"
            >
              Explore offers
              <ArrowUpRight size={17} />
            </button>
          </div>

          <div className="relative min-h-[190px] md:min-h-full overflow-hidden">
            <motion.img
              initial={{ opacity: 0, scale: 1.12 }}
              whileInView={{ opacity: 1, scale: 1 }}
              viewport={{ once: true }}
              transition={{ duration: 1 }}
              src="https://images.unsplash.com/photo-1542838132-92c53300491e?w=1000"
              alt="Fresh grocery selection"
              className="absolute inset-0 w-full h-full object-cover"
            />

            <div className="absolute inset-0 bg-gradient-to-t from-[#25291F]/40 to-transparent md:bg-gradient-to-r md:from-[#965132]/20 md:to-transparent" />

            <motion.div
              animate={{ y: [0, -8, 0], rotate: [0, 2, 0] }}
              transition={{ duration: 4, repeat: Infinity }}
              className="absolute bottom-5 right-5 sm:bottom-8 sm:right-8 bg-[#F4F0E6] text-[#2C361D] rounded-2xl p-5 shadow-xl"
            >
              <p className="text-[9px] uppercase tracking-[0.2em] text-[#965132] font-bold">
                KiranaMate picks
              </p>
              <p className="editorial text-3xl mt-1">Fresh finds.</p>
              <p className="text-xs text-[#777563] mt-1">Everyday favourites.</p>
            </motion.div>
          </div>
        </div>
      </motion.div>
    </section>
  );
}
