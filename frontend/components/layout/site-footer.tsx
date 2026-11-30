import { useMemo } from "react";

export function SiteFooter() {
  const year = useMemo(() => new Date().getFullYear(), []);
  return (
    <footer className="border-t bg-muted/40 group-has-[.chat-page]/shell:hidden">
      <div className="mx-auto max-w-7xl px-4 py-6 text-center text-sm text-muted-foreground sm:px-6">
        <p>© {year} TodoBarato AI. Comparador de precios.</p>
        <p className="mt-1">
          Precios de tiendas chilenas vía{" "}
          <a href="https://www.solotodo.cl" target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-foreground">
            SoloTodo
          </a>
          .
        </p>
      </div>
    </footer>
  );
}
