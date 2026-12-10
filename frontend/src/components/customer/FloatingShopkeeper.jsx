
import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { Store } from "lucide-react";

export default function FloatingShopkeeper() {
  return (
    <motion.div
      className="fixed bottom-8 right-6 z-[9999]"
      animate={{ y: [0, -10, 0] }}
      transition={{ duration: 2, repeat: Infinity }}
    >
      <Link
        to="/ai-shopping"
        title="Chat with NEARLY AI"
        className="flex h-16 w-16 items-center justify-center rounded-full bg-[#2C361D] text-[#F4F0E6] shadow-2xl ring-4 ring-[#CDB694] hover:scale-110 transition-transform"
      >
        <Store size={32} />
      </Link>
    </motion.div>
  );
}
