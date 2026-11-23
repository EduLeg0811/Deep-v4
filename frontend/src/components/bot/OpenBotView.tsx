import { ArrowLeft, BookOpen, Check, Copy, Database, Download, Loader2, MessageSquareText, Plus, RefreshCw, Send, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../lib/api";
import { CitationsProvider } from "../../lib/citations";
import { titleCase } from "../../lib/text";
import type { BotSession, BotSessionSummary, BotStyle, Citation, HistoryItem } from "../../lib/types";
import { CitationPane } from "../CitationPane";
import { cx, Markdown } from "../ui";

const STYLES: { id: BotStyle; label: string; hint: string }[] = [
  { id: "analitico", label: "Analítico", hint: "Articula trechos [T#] e separa análise das citações literais" },
  { id: "enciclopedico", label: "Enciclopédico", hint: "Máxima fidelidade terminológica, sem extrapolações" },
  { id: "autopesquisa", label: "Autopesquisa", hint: "Fundamenta nos trechos e propõe perguntas diagnósticas" },
];

const ROUTE_LABEL: Record<string, string> = {
  followup: "acompanhamento",
  simples: "via rápida",
  analitica: "Mini-Funil",
  pesquisa: "base salva",
};

const STARTERS = [
  "O que é pen na Conscienciologia?",
  "Qual a diferença entre acoplamento energético e assédio interconsciencial?",
  "Que critérios e técnicas o corpus aponta para qualificar a tenepes?",
];

export function OpenBotView({
  sources,
  history,
  onDeepResearch,
  onBack,
}: {
  sources: string[];
  history: HistoryItem[];
  onDeepResearch: (term: string) => void;
  onBack: () => void;
}) {
  const [sessions, setSessions] = useState<BotSessionSummary[]>([]);
  const [session, setSession] = useState<BotSession | null>(null);
  const [citations, setCitations] = useState<Citation[]>([]);
  const [citeOpen, setCiteOpen] = useState<string | null>(null);
  const [attachedIds, setAttachedIds] = useState<string[]>([]);
  const [style, setStyle] = useState<BotStyle>("analitico");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  const [ontoStats, setOntoStats] = useState<{ concepts: number; assertions: number; edges: number } | null>(null);
  const [rebuildingOnto, setRebuildingOnto] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  const doneHistory = useMemo(
    () => history.filter((h) => h.status === "done" && !h.archived).slice(0, 12),
    [history],
  );

  useEffect(() => {
    let live = true;
    api.botOntologyStats().then((s) => { if (live) setOntoStats(s); }).catch(() => undefined);
    api.botSessions()
      .then(async ({ items }) => {
        if (!live) return;
        const openItems = items.filter((s) => s.mode === "open" || !s.researchIds.length);
        setSessions(openItems);
        if (openItems.length) {
          const loaded = await api.botGetSession(openItems[0].id);
          if (!live) return;
          setSession(loaded.session);
          setStyle(loaded.session.style);
          setAttachedIds(loaded.session.researchIds ?? []);
          setCitations(loaded.citations);
        }
      })
      .catch((e: Error) => { if (live) setError(e.message); });
    return () => {
      live = false;
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [session?.messages.length, busy]);

  const toggleAttach = (id: string) => {
    if (session && session.messages.length > 0) return;
    setAttachedIds((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : cur.length < 5 ? [...cur, id] : cur));
  };

  const refreshSessions = async () => {
    const { items } = await api.botSessions();
    setSessions(items.filter((s) => s.mode === "open" || !s.researchIds.length));
  };

  const ensureSession = async (): Promise<BotSession> => {
    if (session) return session;
    const created = await api.botCreateSession(attachedIds, style, undefined, undefined, { mode: "open", sources });
    setSession(created.session);
    await refreshSessions();
    return created.session;
  };

  const send = async (rawQuestion?: string) => {
    const q = (rawQuestion ?? input).trim();
    if (!q || busy) return;
    setError(null);
    setBusy(true);
    setStatus("Consultando o corpus…");
    if (!rawQuestion) setInput("");
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const active = await ensureSession();
      const res = await api.botSendMessage(active.id, q, { style, onStatus: setStatus, signal: ctrl.signal });
      setSession(res.session);
      setCitations(res.citations);
      await refreshSessions();
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
    } finally {
      setBusy(false);
      setStatus("");
      abortRef.current = null;
    }
  };

  const startNew = () => {
    if (busy) return;
    setSession(null);
    setCitations([]);
    setCiteOpen(null);
    setError(null);
  };

  const openChat = async (id: string) => {
    if (busy || session?.id === id) return;
    setError(null);
    setCiteOpen(null);
    try {
      const loaded = await api.botGetSession(id);
      setSession(loaded.session);
      setStyle(loaded.session.style);
      setAttachedIds(loaded.session.researchIds ?? []);
      setCitations(loaded.citations);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const removeChat = async (id: string) => {
    if (busy) return;
    try {
      await api.botDeleteSession(id);
      await refreshSessions();
      if (session?.id === id) {
        setSession(null);
        setCitations([]);
        setCiteOpen(null);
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

  const activeCite = useMemo(() => citations.find((c) => c.id === citeOpen) ?? null, [citations, citeOpen]);
  const messages = session?.messages ?? [];

  return (
    <CitationsProvider items={citations} onOpen={setCiteOpen} active={citeOpen}>
      <div className="mx-auto flex h-full max-w-6xl gap-5 px-4 py-6 sm:px-8">
        <div className="flex min-w-0 flex-1 flex-col">
          {/* Cabeçalho */}
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={onBack}
                className="inline-flex items-center gap-1 rounded-xl border border-line bg-surface px-2.5 py-1.5 text-xs text-ink-soft hover:text-ink"
              >
                <ArrowLeft size={14} /> Pesquisas
              </button>
              <div>
                <div className="flex items-center gap-2">
                  <MessageSquareText size={18} className="text-[var(--tone-teal-fg)]" />
                  <h1 className="font-serif text-2xl font-semibold tracking-tight text-ink">BOT Ontológico</h1>
                </div>
                <p className="text-xs text-muted">
                  Perguntas simples ou análises profundas ao vivo sobre o corpus, com citações [T#] verificadas.
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {sessions.length > 0 && (
                <select
                  aria-label="Conversas do BOT"
                  value={session?.id ?? ""}
                  onChange={(e) => e.target.value && void openChat(e.target.value)}
                  className="max-w-[220px] rounded-xl border border-line bg-surface px-2.5 py-1.5 text-xs text-ink-soft"
                >
                  <option value="">Nova conversa</option>
                  {sessions.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.title} ({s.messageCount})
                    </option>
                  ))}
                </select>
              )}
              <button
                type="button"
                onClick={startNew}
                disabled={busy}
                className="inline-flex items-center gap-1 rounded-xl border border-line bg-surface px-3 py-1.5 text-xs font-medium text-ink-soft hover:text-ink disabled:opacity-50"
              >
                <Plus size={14} /> Nova
              </button>
              {session && messages.length > 0 && (
                <a
                  href={api.botDocxUrl(session.id)}
                  title="Exportar conversa para Word (.docx)"
                  className="inline-flex items-center gap-1 rounded-xl border border-line bg-surface px-2.5 py-1.5 text-xs font-medium text-ink-soft hover:text-ink"
                >
                  <Download size={13} /> .docx
                </a>
              )}
              {session && (
                <button
                  type="button"
                  onClick={() => void removeChat(session.id)}
                  disabled={busy}
                  title="Apagar conversa"
                  className="rounded-xl border border-line bg-surface p-1.5 text-muted hover:text-[var(--tone-rose-fg)] disabled:opacity-50"
                >
                  <Trash2 size={14} />
                </button>
              )}
            </div>
          </div>

          {/* Barra de estilo + pesquisas anexadas */}
          <div className="mb-4 space-y-2 rounded-2xl border border-line bg-surface px-4 py-3 text-xs">
            <div className="flex flex-wrap items-center gap-1.5">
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
                      ? "border-ink bg-ink font-medium text-paper"
                      : "border-line bg-paper text-ink-soft hover:border-line-strong",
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
              <span className={cx("inline-flex items-center gap-1.5 text-[11px] text-muted", !(session && session.totalCost > 0) && "ml-auto")}>
                <Database size={12} />
                Ontologia: {ontoStats ? `${ontoStats.concepts} conc. · ${ontoStats.assertions} afirm.` : "—"}
                <button
                  type="button"
                  disabled={rebuildingOnto}
                  title="Reindexar pesquisas concluídas na Ontologia Viva"
                  onClick={async () => {
                    setRebuildingOnto(true);
                    try {
                      const r = await api.botOntologyRebuild();
                      setOntoStats(r.stats);
                    } finally {
                      setRebuildingOnto(false);
                    }
                  }}
                  className="rounded p-0.5 text-ink-soft hover:bg-paper hover:text-ink disabled:opacity-50"
                >
                  <RefreshCw size={11} className={rebuildingOnto ? "animate-spin" : ""} />
                </button>
              </span>
            </div>
            {doneHistory.length > 0 && (!session || session.messages.length === 0) && (
              <div className="flex flex-wrap items-center gap-1.5 border-t border-line/60 pt-2">
                <span className="inline-flex items-center gap-1 text-muted">
                  <BookOpen size={12} /> Anexar pesquisas salvas (opcional):
                </span>
                {doneHistory.slice(0, 6).map((h) => {
                  const on = attachedIds.includes(h.id);
                  return (
                    <button
                      key={h.id}
                      type="button"
                      onClick={() => toggleAttach(h.id)}
                      className={cx(
                        "rounded-full border px-2.5 py-0.5 text-[11.5px] transition",
                        on
                          ? "border-[var(--tone-teal-bd)] bg-[var(--tone-teal-bg)] font-medium text-[var(--tone-teal-fg)]"
                          : "border-line bg-paper text-muted hover:text-ink",
                      )}
                    >
                      {on ? "✓ " : "+ "}{titleCase(h.term)}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Área de mensagens */}
          <div className="flex-1 space-y-4 overflow-y-auto rounded-2xl border border-line bg-surface p-4">
            {messages.length === 0 && !busy && (
              <div className="space-y-3 py-6 text-center">
                <p className="mx-auto max-w-xl text-sm text-muted">
                  Pergunte qualquer tema da Conscienciologia — o BOT detecta automaticamente se basta uma{" "}
                  <strong className="font-medium text-ink">via rápida</strong> ou um{" "}
                  <strong className="font-medium text-ink">Mini-Funil ao vivo</strong>, sempre com citações{" "}
                  <code className="text-xs">[T#]</code> verificadas.
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {STARTERS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => void send(q)}
                      className="rounded-xl border border-line bg-paper px-3 py-2 text-left text-xs text-ink-soft transition hover:border-line-strong hover:text-ink"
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
                  "rounded-xl px-4 py-3 text-sm",
                  m.role === "user"
                    ? "ml-auto max-w-[82%] bg-ink text-paper"
                    : "border border-line bg-paper/60 text-ink",
                )}
              >
                {m.role === "user" ? (
                  <p className="whitespace-pre-wrap">{m.content}</p>
                ) : (
                  <>
                    {m.lowCoverage && (
                      <div className="mb-2.5 rounded-lg border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-3 py-1.5 text-[11.5px] text-[var(--tone-amber-fg)]">
                        Escopo com poucos elementos ({m.retrievedCount ?? 0} trecho(s) relevantes nas obras selecionadas).
                        Se quiser ampliar a busca, ajuste o filtro de obras na barra lateral.
                      </div>
                    )}
                    <div className="prose-sm max-w-none">
                      <Markdown>{m.content}</Markdown>
                    </div>
                    <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-line/60 pt-2 text-[11px] text-muted">
                      {m.route && (
                        <span className="rounded-full bg-surface px-2 py-0.5 font-medium text-ink-soft">
                          {ROUTE_LABEL[m.route] ?? m.route}
                        </span>
                      )}
                      <span>{m.retrievedCount ?? 0} trechos</span>
                      {m.citations && <span>{m.citations.length} citações [T#]</span>}
                      {m.model && <span>{m.model}</span>}
                      {m.costUsd != null && <span className="tabular-nums">US$ {m.costUsd.toFixed(4)}</span>}
                      {m.concepts && m.concepts.length > 0 && (
                        <button
                          type="button"
                          onClick={() => onDeepResearch(m.concepts!.slice(0, 2).join(" e "))}
                          className="inline-flex items-center gap-1 rounded-full border border-[var(--tone-teal-bd)] bg-[var(--tone-teal-bg)] px-2.5 py-0.5 font-medium text-[var(--tone-teal-fg)] hover:brightness-95"
                        >
                          <Sparkles size={11} /> Aprofundar em Deep Research
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => copyMessage(m.content, i)}
                        className="ml-auto inline-flex items-center gap-1 text-ink-soft hover:text-ink"
                      >
                        {copiedIdx === i ? <><Check size={12} /> Copiado</> : <><Copy size={12} /> Copiar</>}
                      </button>
                    </div>
                  </>
                )}
              </div>
            ))}

            {busy && (
              <div role="status" className="flex items-center gap-2 rounded-xl border border-line bg-paper/60 px-4 py-3 text-xs text-muted">
                <Loader2 size={14} className="animate-spin" />
                <span>{status || "Consultando o corpus…"}</span>
              </div>
            )}

            {error && (
              <p role="alert" className="rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-3.5 py-2.5 text-xs text-[var(--tone-rose-fg)]">
                {error}
              </p>
            )}
            <div ref={endRef} />
          </div>

          {/* Composer */}
          <form
            onSubmit={(e) => { e.preventDefault(); void send(); }}
            className="mt-3 flex items-end gap-2 rounded-2xl border border-line bg-surface p-3"
          >
            <textarea
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void send();
                }
              }}
              placeholder="Faça uma pergunta simples ou peça uma análise profunda sobre o corpus…"
              disabled={busy}
              className="max-h-40 min-h-[44px] flex-1 resize-y rounded-xl border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted focus:border-line-strong focus:outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              className="inline-flex h-[44px] items-center gap-1.5 rounded-xl bg-ink px-5 text-sm font-medium text-paper transition hover:opacity-90 disabled:opacity-40"
            >
              <Send size={14} /> Enviar
            </button>
          </form>
        </div>

        {/* Painel lateral de citação clicável [T#] */}
        {activeCite && (
          <div className="hidden w-[360px] shrink-0 lg:block">
            <CitationPane id={activeCite.id} item={activeCite} onPick={setCiteOpen} onClose={() => setCiteOpen(null)} />
          </div>
        )}
      </div>
    </CitationsProvider>
  );
}
