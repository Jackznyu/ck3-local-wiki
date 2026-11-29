/// <reference types="vite/client" />

declare const __PROJECT_ROOT__: string;

declare module 'virtual:local-docs' {
  export interface LocalDocItem {
    id: string;
    filename: string;
    title: string;
    category: string;
    summary: string;
    updated: string;
    content: string;
  }
  export const localDocs: LocalDocItem[];
  export default localDocs;
}
