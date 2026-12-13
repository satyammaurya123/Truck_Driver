/// <reference types="vite/client" />

// Types for import.meta.env. Strict mode makes a misspelled VITE_ name a type error
// instead of a silent `undefined`.
interface ViteTypeOptions {
  strictImportMetaEnv: unknown;
}

interface ImportMetaEnv {
  /** The back end's address, such as https://api.example.com. Required in production builds. */
  readonly VITE_API_BASE_URL?: string;
}
