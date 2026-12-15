import axios from "axios";

const API_BASE = import.meta.env.VITE_API_URL || "";

const api = axios.create({
  baseURL: API_BASE,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem("nexora_token") || localStorage.getItem("nexora_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const reqUrl = error.config?.url || "";
      if (!reqUrl.includes("/api/auth/login")) {
        localStorage.removeItem("nexora_token");
        sessionStorage.removeItem("nexora_token");
        window.dispatchEvent(new Event("nexora:unauthorized"));
      }
    }
    return Promise.reject(error);
  }
);

export default api;
