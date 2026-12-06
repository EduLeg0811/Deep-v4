import { Check, Copy, Download, Loader2, MessageSquareText, Plus, Send, Trash2, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../lib/api";
import { useStoredState } from "../../lib/settings";
import type { BotSession, BotSessionSummary, BotSettings, BotStyle, Citation } from "../../lib/types";
import { cx, Markdown } from "../ui";
import { EditorialReport } from "./EditorialReport";
import { MODELO_RACIOCINIO } from "../../lib/modelos.gerado";

const DEFAULT_BOT_MODEL_PREFS: Pick<BotSettings, "model" | "effort"> = {
  model: MODELO_RACIOCINIO,
  effort: "low",
};

const STYLES: { id: BotStyle; label: string; hint: string }[] = [
  { id: "analitico", label: "Analítico", hint: "Articula trechos [T#] e separa análise das citações literais" },
  { id: "enciclopedico", label: "Enciclopédico", hint: "Máxima fidelidade terminológica, sem extrapolações" },
  { id: "autopesquisa", label: "Autopesquisa", hint: "Fundamenta nos trechos e propõe perguntas diagnósticas" },
];

export function ResearchBotPane({
  researchId,
  term,
  onCitations,
  onClose,
}: {
  researchId: string;
  term: string;
  onCitations?: (items: Citation[]) => void;
  onClose: () => void;
}) {
  const [botPrefs] = useStoredState<Partial<BotSettings>>("dr.botSettings", DEFAULT_BOT_MODEL_PREFS);
  const botModel = botPrefs.model || DEFAULT_BOT_MODEL_PREFS.model;
  const botEffort = botPrefs.effort || DEFAULT_BOT_MODEL_PREFS.effort;
  const [sessions, setSessions] = useState<BotSessionSummary[]>([]);
  const [session, setSession] = useState<BotSession | null>(null);
  const [style, setStyle] = useState<BotStyle>("analitico");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  const starters = useMemo(() => [
    `Quais são os critérios e condições mais importantes sobre «${term}» nesta pesquisa?`,
    `Sintetize os pontos-chave de «${term}» para minha autopesquisa prática.`,
    `Quais contrapontos, riscos ou lacunas aparecem nos trechos sobre «${term}»?`,
  ], [term]);

  useEffect(() => {
    let live = true;
    api.botSessions(researchId)
      .then(async ({ items }) => {
        if (!live) return;
        setSessions(items);
        if (items.length) {
          const loaded = await api.botGetSession(items[0].id);
          if (!live) return;
          setSession(loaded.session);
          setStyle(loaded.session.style);
          if (loaded.citations.length) onCitations?.(loaded.citations);
        }
      })
      .catch((e: Error) => { if (live) setError(e.message); });
    return () => {
      live = false;
      abortRef.current?.abort();
    };
  }, [researchId, onCitations]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [session?.messages.length, busy]);

  const ensureSession = async (): Promise<BotSession> => {
    if (session) return session;
    const created = await api.botCreateSession([researchId], style, botModel, botEffort);
    setSession(created.session);
    const { items } = await api.botSessions(researchId);
    setSessions(items);
    return created.session;
  };

  const send = async (rawQuestion?: string) => {
    const q = (rawQuestion ?? input).trim();
    if (!q || busy) return;
    setError(null);
    setBusy(true);
    setStatus("Preparando consulta sobre a Base Canônica…");
    if (!rawQuestion) setInput("");
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const active = await ensureSession();
      const res = await api.botSendMessage(active.id, q, {
        style,
        model: botModel,
        effort: botEffort,
        onStatus: setStatus,
        signal: ctrl.signal,
      });
      setSession(res.session);
      if (res.citations.length) onCitations?.(res.citations);
      const { items } = await api.botSessions(researchId);
      setSessions(items);
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
    } finally {
      setBusy(false);
      setStatus("");
      abortRef.current = null;
    }
  };

  const newChat = async () => {
    if (busy) return;
    setError(null);
    try {
      const created = await api.botCreateSession([researchId], style, botModel, botEffort);
      setSession(created.session);
      const { items } = await api.botSessions(researchId);
      setSessions(items);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const openChat = async (id: string) => {
    if (busy || session?.id === id) return;
    setError(null);
    try {
      const loaded = await api.botGetSession(id);
      setSession(loaded.session);
      setStyle(loaded.session.style);
      if (loaded.citations.length) onCitations?.(loaded.citations);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const removeChat = async (id: string) => {
    if (busy) return;
    try {
      await api.botDeleteSession(id);
      const { items } = await api.botSessions(researchId);
      setSessions(items);
      if (session?.id === id) {
        if (items.length) {
          const loaded = await api.botGetSession(items[0].id);
          setSession(loaded.session);
        } else {
          setSession(null);
        }
      }
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const copyMessage = (text: string, idx: number) => {
    void navigator.clipboard?.writeText(text);
    setCopiedIdx(idx);
    setTimeout(() => setCopiedIdx((cur) => (cur === idx ? null : cur)), 1500);
  };

  const messages = session?.messages ?? [];

  return (
    <section aria-label="Conversar com a pesquisa" className="rounded-2xl border border-line bg-surface shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
        <div className="flex items-center gap-2">
          <MessageSquareText size={16} className="text-clay" />
          <h2 className="font-serif text-[1.05rem] font-semibold text-ink">
            Conversar com esta pesquisa
          </h2>
          <span className="rounded-full bg-clay-soft/70 px-2 py-0.5 text-[11px] font-medium text-clay">
            Base Canônica verificada
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          {sessions.length > 0 && (
            <select
              aria-label="Conversas desta pesquisa"
              value={session?.id ?? ""}
              onChange={(e) => e.target.value && void openChat(e.target.value)}
              className="max-w-[200px] rounded-lg border border-line bg-paper px-2 py-1 text-xs text-ink-soft"
            >
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title} ({s.messageCount})
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={() => void newChat()}
            disabled={busy}
            title="Nova conversa"
            className="inline-flex items-center gap-1 rounded-lg border border-line bg-paper px-2 py-1 text-xs text-ink-soft hover:text-ink disabled:opacity-50"
          >
            <Plus size={13} /> Nova
          </button>
          {session && messages.length > 0 && (
            <a
              href={api.botDocxUrl(session.id)}
              title="Exportar conversa para Word (.docx)"
              className="inline-flex items-center gap-1 rounded-lg border border-line bg-paper px-2 py-1 text-xs text-ink-soft hover:text-ink"
            >
              <Download size={12} /> .docx
            </a>
          )}
          {session && (
            <button
              type="button"
              onClick={() => void removeChat(session.id)}
              disabled={busy}
              title="Apagar esta conversa"
              className="rounded-lg p-1 text-muted hover:bg-paper hover:text-[var(--tone-rose-fg)] disabled:opacity-50"
            >
              <Trash2 size={14} />
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar painel de conversa"
            className="rounded-lg p-1 text-muted hover:bg-paper hover:text-ink"
          >
            <X size={15} />
          </button>
        </div>
      </div>

      {/* Seletor de estilo epistemológico */}
      <div className="flex flex-wrap items-center gap-1.5 border-b border-line/70 bg-paper/40 px-4 py-2 text-xs">
        <span className="mr-1 text-muted">Estilo:</span>
        {STYLES.map((s) => (
          <button
            key={s.id}
            type="button"
            title={s.hint}
            onClick={() => setStyle(s.id)}
            className={cx(
              "rounded-full border px-2.5 py-0.5 transition-colors",
              style === s.id
                ? "border-clay/40 bg-clay-soft font-medium text-clay"
                : "border-line bg-surface text-ink-soft hover:border-line-strong",
            )}
          >
            {s.label}
          </button>
        ))}
        {session && session.totalCost > 0 && (
          <span className="ml-auto text-[11px] text-muted tabular-nums">
            Sessão: US$ {session.totalCost.toFixed(4)}
          </span>
        )}
      </div>

      {/* Área de mensagens */}
      <div className="max-h-[460px] space-y-4 overflow-y-auto px-4 py-4">
        {messages.length === 0 && !busy && (
          <div className="space-y-2.5 text-sm">
            <p className="text-muted">
              Faça perguntas, peça análises ou comparações sobre os blocos e a Base Canônica de{" "}
              <strong className="font-medium text-ink">«{term}»</strong>. Todas as citações <code className="text-xs">[T#]</code> são
              verificadas e clicáveis.
            </p>
            <div className="flex flex-wrap gap-2">
              {starters.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => void send(q)}
                  className="rounded-xl border border-line bg-paper px-3 py-1.5 text-left text-xs text-ink-soft transition hover:border-line-strong hover:text-ink"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div
            key={`${m.at}-${i}`}
            className={cx(
              "rounded-xl px-3.5 py-2.5 text-sm",
              m.role === "user"
                ? "ml-auto max-w-[85%] border border-line/80 bg-sidebar text-ink"
                : "border border-line bg-paper/60 text-ink",
            )}
          >
            {m.role === "user" ? (
              <p className="whitespace-pre-wrap">{m.content}</p>
            ) : (
              <>
                <div className="prose-sm max-w-none">
                  <Markdown>{m.content}</Markdown>
                </div>
                <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line/60 pt-2 text-[11px] text-muted">
                  <span>{m.retrievedCount ?? 0} trechos consultados</span>
                  {m.citations && <span>{m.citations.length} citações [T#]</span>}
                  {m.model && <span>{m.model}</span>}
                  {m.costUsd != null && <span className="tabular-nums">US$ {m.costUsd.toFixed(4)}</span>}
                  <button
                    type="button"
                    onClick={() => copyMessage(m.content, i)}
                    className="ml-auto inline-flex items-center gap-1 text-ink-soft hover:text-ink"
                  >
                    {copiedIdx === i ? <><Check size={12} /> Copiado</> : <><Copy size={12} /> Copiar</>}
                  </button>
                </div>
                {session && <EditorialReport chatId={session.id} index={i} message={m} />}
              </>
            )}
          </div>
        ))}

        {busy && (
          <div role="status" className="flex items-center gap-2 rounded-xl border border-line bg-paper/60 px-3.5 py-2.5 text-xs text-muted">
            <Loader2 size={14} className="animate-spin" />
            <span>{status || "Consultando a Base Canônica…"}</span>
          </div>
        )}

        {error && (
          <p role="alert" className="rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-3 py-2 text-xs text-[var(--tone-rose-fg)]">
            {error}
          </p>
        )}
        <div ref={endRef} />
      </div>

      {/* Campo de envio */}
      <form
        onSubmit={(e) => { e.preventDefault(); void send(); }}
        className="flex items-end gap-2 border-t border-line px-4 py-3"
      >
        <textarea
          rows={1}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
          placeholder={`Pergunte ou peça uma análise sobre «${term}»…`}
          disabled={busy}
          className="max-h-32 min-h-[38px] flex-1 resize-y rounded-xl border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted focus:border-line-strong focus:outline-none disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="inline-flex h-[38px] items-center gap-1.5 rounded-xl bg-clay px-4 text-sm font-medium text-white shadow-xs transition hover:brightness-105 disabled:opacity-40"
        >
          <Send size={14} /> Enviar
        </button>
      </form>
    </section>
  );
}
