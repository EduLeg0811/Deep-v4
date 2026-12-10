import { Check, Copy } from "lucide-react";
import { useState } from "react";

/** «Copiar» de uma resposta do bot: copia o texto e mostra «Copiado» por um instante. */
export function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    void navigator.clipboard?.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <button type="button" onClick={copy} className="ml-auto inline-flex items-center gap-1 text-ink-soft hover:text-ink">
      {copied ? <><Check size={12} /> Copiado</> : <><Copy size={12} /> Copiar</>}
    </button>
  );
}
