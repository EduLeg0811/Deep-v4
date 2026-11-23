import { useState } from "react";
import { api } from "../../lib/api";
import type { BotMessage } from "../../lib/types";

export function EditorialReport({ chatId, index, message }: {
  chatId: string; index: number; message: BotMessage;
}) {
  const [open, setOpen] = useState(false);
  const [claimId, setClaimId] = useState("");
  const [reason, setReason] = useState("fonte_inadequada");
  const [alternative, setAlternative] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setStatus("");
    try {
      const saved = await api.reportBotIssue(chatId, { messageIndex: index, claimId: claimId || null, reason, alternative });
      setStatus(saved.reviews?.at(-1)?.note ?? "Problema registrado para revisão.");
    } catch (err) {
      setStatus(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-2 text-xs text-muted">
      <button type="button" aria-expanded={open} className="rounded px-1 py-1 text-ink-soft hover:underline"
        onClick={() => setOpen(!open)}>Sinalizar problema</button>
      {open && (
        <form className="mt-2 max-w-lg space-y-2" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
          {Boolean(message.publishedClaims?.length) && (
            <label className="block">
              Afirmação
              <select className="mt-1 block w-full rounded border border-line bg-paper p-1.5"
                value={claimId} disabled={busy} onChange={(e) => setClaimId(e.target.value)}>
                <option value="">Resposta inteira</option>
                {message.publishedClaims?.map((claim, i) => <option key={`${claim.id}-${i}`} value={claim.id}>{claim.text}</option>)}
              </select>
            </label>
          )}
          <label className="block">
            Motivo
            <select className="mt-1 block w-full rounded border border-line bg-paper p-1.5"
              value={reason} disabled={busy} onChange={(e) => setReason(e.target.value)}>
              <option value="fonte_inadequada">Fonte inadequada</option>
              <option value="sentido_trocado">Sentido trocado</option>
              <option value="item_omitido">Item omitido</option>
            </select>
          </label>
          <label className="block">
            Passagem alternativa (opcional)
            <textarea className="mt-1 block w-full rounded border border-line bg-paper p-1.5" rows={2} maxLength={4000}
              value={alternative} disabled={busy} onChange={(e) => setAlternative(e.target.value)} />
          </label>
          <button type="submit" disabled={busy} className="rounded border border-line px-2 py-1 text-clay">
            {busy ? "Registrando…" : "Registrar problema"}
          </button>
          {status && <p role="status">{status}</p>}
        </form>
      )}
    </div>
  );
}
