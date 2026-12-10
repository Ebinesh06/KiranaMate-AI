import { products as presentationProducts } from "./data/products.js";

const LOCAL_API_BASE_URL = "http://127.0.0.1:8000";
const configuredApiBaseUrl = (import.meta.env.VITE_API_URL || "").trim();

export const API_BASE_URL = (configuredApiBaseUrl || LOCAL_API_BASE_URL)
  .replace(/\/+$/, "")
  .replace(/\/api$/i, "");

const presentationImages = {
  "Instant Food": presentationProducts.find(
    (product) => product.category === "Instant Food"
  )?.image,
  Dairy: presentationProducts.find(
    (product) => product.category === "Dairy"
  )?.image,
  Biscuits: presentationProducts.find(
    (product) => product.category === "Snacks"
  )?.image,
};

export function mapInventoryProduct(product) {
  const price = Number(product.price);

  return {
    id: product.id,
    name: product.name,
    category: product.category,
    price,
    mrp: price,
    stock: Number(product.stock),
    image: presentationImages[product.category] || "",
    unit: "",
    popular: false,
    tag: "",
  };
}

export async function apiRequest(path, options = {}, fallbackMessage = "The request failed.") {
  let response;
  const apiPath = path.startsWith("/") ? path : `/${path}`;
  try {
    response = await fetch(`${API_BASE_URL}${apiPath}`, options);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error(`Could not connect to the backend at ${API_BASE_URL}.`, {
      cause: error,
    });
  }

  let data;
  try {
    data = await response.json();
  } catch (error) {
    const message = response.ok
      ? "The backend returned an invalid JSON response."
      : `${fallbackMessage} (HTTP ${response.status})`;
    throw new Error(message, { cause: error });
  }

  if (!response.ok) {
    const detail = data.detail;
    const validationErrors = Array.isArray(detail?.errors)
      ? detail.errors.map((item) => item.error || item.message).filter(Boolean).join(" ")
      : "";
    const message =
      typeof detail === "string"
        ? detail
        : detail?.message || detail?.error || validationErrors || data.error;
    throw new Error(message || fallbackMessage);
  }

  return data;
}
