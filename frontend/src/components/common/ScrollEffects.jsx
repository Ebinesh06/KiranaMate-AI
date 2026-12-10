
import { useEffect } from "react";

export default function ScrollEffects() {
  useEffect(() => {
    const selector = "main section, main footer, .product-card";
    const observed = new WeakSet();

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
          } else {
            entry.target.classList.remove("is-visible");
          }
        });
      },
      {
        threshold: 0.12,
        rootMargin: "0px 0px -35px 0px",
      }
    );

    const observeElements = () => {
      document.querySelectorAll(selector).forEach((element) => {
        if (!observed.has(element)) {
          observed.add(element);
          element.classList.add("scroll-reveal");
          observer.observe(element);
        }
      });
    };

    observeElements();

    const mutationObserver = new MutationObserver(observeElements);

    mutationObserver.observe(document.body, {
      childList: true,
      subtree: true,
    });

    return () => {
      observer.disconnect();
      mutationObserver.disconnect();
    };
  }, []);

  return null;
}
