
import { motion } from "framer-motion";

export default function AnimatedHeadline({
  lines = [],
  className = "",
  delay = 0,
}) {
  return (
    <h1 className={className}>
      {lines.map((line, lineIndex) => (
        <span key={lineIndex} className="block overflow-hidden">
          <motion.span
            initial={{ y: "110%", opacity: 0 }}
            animate={{ y: "0%", opacity: 1 }}
            transition={{
              duration: 0.85,
              delay: delay + lineIndex * 0.18,
              ease: [0.22, 1, 0.36, 1],
            }}
            className="block"
          >
            {line}
          </motion.span>
        </span>
      ))}
    </h1>
  );
}
