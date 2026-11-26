import { defineConfig } from "vite";

export default defineConfig({
  server: {
    host: "127.0.0.1",
    proxy: {
      "/v1": { target: "http://127.0.0.1:8000" },
      "/docs": { target: "http://127.0.0.1:8000" },
      "/openapi.json": { target: "http://127.0.0.1:8000" },
    },
  },
});
