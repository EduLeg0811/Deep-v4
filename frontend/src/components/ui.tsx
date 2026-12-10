import { createContext, useContext, useEffect, useId, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { ChevronDown, Info, ScanSearch, X, type LucideIcon } from "lucide-react";
import { motion } from "motion/react";
import { AuditContext } from "../lib/audit";
import { CardBack } from "./CardBack";
import ReactMarkdown, { type Components } from "react-markdown";
import { CiteGroup, citeLinks } from "../lib/citations";
import remarkGfm from "remark-gfm";
import { toneVars, type Tone } from "../lib/tones";
import { useViewMode } from "../lib/viewMode";

export function cx(...parts: (string | false | null | undefined)[]) {
  return parts.filter(Boolean).join(" ");
}

/** Ícone ⓘ discreto: explica algo ao passar o mouse, focar ou clicar. Em portal, pois os cards cortam o que vaza. */
export function InfoTip({ children, label = "Mais informações" }: { children: ReactNode; label?: string }) {
  const tooltipId = useId();
  const btn = useRef<HTMLButtonElement>(null);
  const [pos, setPos] = useState<{ y: number; left: number; above: boolean; maxHeight: number } | null>(null);
  const width = Math.min(320, (typeof window !== "undefined" ? window.innerWidth : 1024) - 24);
  const show = () => {
    const r = btn.current?.getBoundingClientRect();
    if (!r) return;
    const below = window.innerHeight - r.bottom - 18;
    const above = below < Math.min(240, r.top - 18);
    setPos({
      y: above ? r.top : r.bottom,
      left: Math.max(12, Math.min(r.right - width, window.innerWidth - width - 12)),
      above,
      maxHeight: Math.max(48, above ? r.top - 18 : below),
    });
  };
  const hide = () => setPos(null);
  // posição fixa: ao rolar, o ícone sai do lugar, então o tooltip fecha
  const open = pos !== null;
  useEffect(() => {
    if (!open) return;
    const close = (event: Event) => {
      if (event.target instanceof Element && event.target.id === tooltipId) return;
      setPos(null);
    };
    const escape = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") close(event);
    };
    window.addEventListener("scroll", close, true);
    window.addEventListener("keydown", escape);
    window.addEventListener("resize", close);
    return () => {
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("keydown", escape);
      window.removeEventListener("resize", close);
    };
  }, [open, tooltipId]);
  return (
    <>
      <button
        ref={btn} type="button" aria-label={label} aria-describedby={open ? tooltipId : undefined}
        onMouseEnter={show} onMouseLeave={(e) => {
          if (e.relatedTarget instanceof Node && document.getElementById(tooltipId)?.contains(e.relatedTarget)) return;
          if (document.activeElement !== btn.current) hide();
        }} onFocus={show} onBlur={hide}
        onClick={show}
        className="grid size-6 place-items-center rounded-full text-muted transition-colors hover:text-ink focus-visible:text-ink"
      >
        <Info size={13} aria-hidden />
      </button>
      {pos && createPortal(
        <div id={tooltipId} role="tooltip" onMouseLeave={() => { if (document.activeElement !== btn.current) hide(); }}
          style={{ top: pos.y, left: pos.left, width, maxHeight: pos.maxHeight, transform: pos.above ? "translateY(-100%)" : undefined }}
          className="fixed z-[80] overflow-auto rounded-xl border border-line bg-surface px-3 py-2.5 text-[12px] leading-relaxed text-ink shadow-[0_14px_40px_-18px_rgba(0,0,0,0.35)]">
          {children}
        </div>,
        document.body,
      )}
    </>
  );
}

const MD_COMPONENTS: Components = {
  // [T3] vira link interno em citeLinks; aqui, a marca clicável que abre o trecho citado
  a: ({ href, children, ...rest }) =>
    href?.startsWith("#cite-") ? (
      <CiteGroup ids={href.slice(6).split(",")} />
    ) : (
      <a href={href} {...rest}>{children}</a>
    ),
};

export function Markdown({
  children,
  className,
  onResearch,
}: {
  children: string;
  className?: string;
  onResearch?: (term: string) => void;
}) {
  const components: Components = useMemo(() => {
    if (!onResearch) return MD_COMPONENTS;
    return {
      ...MD_COMPONENTS,
      strong: ({ children, ...rest }: { children?: ReactNode }) => {
        const text = typeof children === "string" ? children.trim() : "";
        // Se for um termo substantivo curto (1 a 4 palavras) e não um rótulo fixo como "Predispõe:" ou "Bloqueia:"
        const isLabel = /^(?:predispõe|decorre|opõe|bloqueia|definição|síntese|nota|exemplo)\s*:?$/i.test(text);
        if (text && !isLabel && text.split(/\s+/).length <= 5) {
          const clean = text.replace(/[:.]+$/, "").trim();
          return (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onResearch(clean);
              }}
              title={`Pesquisar «${clean}»`}
              className="font-semibold text-ink underline decoration-dotted underline-offset-2 transition-colors hover:text-[var(--tone)]"
            >
              {children}
            </button>
          );
        }
        return <strong {...rest}>{children}</strong>;
      },
    };
  }, [onResearch]);

  return (
    <div className={cx("prose-cons", className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{citeLinks(children)}</ReactMarkdown>
    </div>
  );
}

export function Pill({ tone, children, className }: { tone: Tone; children: ReactNode; className?: string }) {
  return (
    <span
      style={toneVars(tone)}
      className={cx(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium",
        "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]",
        className,
      )}
    >
      {children}
    </span>
  );
}

/** Cor da aba em que o card está: os cards a seguem (null nas abas com regra própria de cores). */
export const TabToneContext = createContext<Tone | null>(null);

export function ToneCard({
  tone: ownTone,
  title,
  icon,
  aside,
  children,
  className,
  style,
  collapsible,
  defaultOpen = true,
  fixedTone,
  audit,
}: {
  tone: Tone;
  title: ReactNode;
  icon?: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
  style?: CSSProperties;
  /** O cabeçalho recolhe e expande o conteúdo; `defaultOpen` diz como começa. */
  collapsible?: boolean;
  defaultOpen?: boolean;
  /** Mantém a cor própria em vez da cor da aba. */
  fixedTone?: boolean;
  /** Chave do verso (lib/audit): o ícone no canto vira o card e mostra como ele foi feito. */
  audit?: string;
}) {
  const tabTone = useContext(TabToneContext);
  const tone = (!fixedTone && tabTone) || ownTone;
  const [open, setOpen] = useState(defaultOpen);
  const shown = !collapsible || open;
  const toggle = collapsible ? { role: "button", tabIndex: 0, onClick: () => setOpen((o) => !o),
    onKeyDown: (e: KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setOpen((o) => !o); } } } : {};
  const chevron = collapsible && <ChevronDown size={16} className={cx("text-muted transition-transform", open && "rotate-180")} />;
  // verso: como o card foi feito (a base de trechos, a seleção, o pedido à LLM, o modelo, o tempo, os Ajustes)
  const env = useContext(AuditContext);
  const [flips, setFlips] = useState(0);
  const auditData = audit && env ? env.get(audit) : null;
  const flipped = flips % 2 === 1 && !!auditData;
  const flipBtn = auditData && (
    <button type="button" onClick={(e) => { e.stopPropagation(); setFlips((n) => n + 1); }}
      onKeyDown={(e) => e.stopPropagation()}
      title={flipped ? "Voltar ao card" : "Como este card foi feito"} aria-label={flipped ? "Voltar ao card" : "Como este card foi feito"}
      className={cx("grid size-6 shrink-0 place-items-center rounded-md transition hover:bg-[var(--tone-bg)] hover:text-[var(--tone)] hover:opacity-100 focus-visible:opacity-100",
        flipped ? "text-[var(--tone)] opacity-100" : "text-muted opacity-30 group-hover:opacity-60")}>
      {flipped ? <X size={14} /> : <ScanSearch size={14} />}
    </button>
  );
  const body = flipped && env && auditData ? <CardBack env={env} audit={auditData} /> : children;
  const backTag = flipped && <span className="text-[11px] font-normal tracking-normal text-muted normal-case">· como foi feito</span>;
  // o giro só a partir do primeiro clique (ao abrir a aba, o card não gira)
  // (antes do primeiro giro, um div simples: sem o motion, que nem roda na renderização no servidor dos testes)
  const turn = (inner: ReactNode) => flips ? (
    <motion.div key={flipped ? "back" : "front"} initial={{ rotateY: -90, opacity: 0.3 }} animate={{ rotateY: 0, opacity: 1 }}
      transition={{ duration: 0.28, ease: "easeOut" }} style={{ transformPerspective: 1400 }}>{inner}</motion.div>
  ) : <div>{inner}</div>;
  if (useViewMode() === "text") {
    // texto corrido: sem moldura nem fundo, só o título com um fio e o conteúdo
    return (
      <section style={{ ...toneVars(tone), ...style }} className={cx("group relative", className)}>
        {turn(<>
        <header {...toggle} className={cx("mb-3 flex items-center gap-2 border-b border-dashed border-[var(--tone-bd)] pb-1.5", collapsible && "cursor-pointer")}>
          {icon && <span className="text-[var(--tone)]">{icon}</span>}
          <h3 className="font-serif text-[1.15rem] font-semibold text-[var(--tone)]">{title} {backTag}</h3>
          <div className="ml-auto">{!flipped && aside}</div>
          {!flipped && chevron}
          {flipBtn}
        </header>
        {(shown || flipped) && <div>{body}</div>}
        </>)}
      </section>
    );
  }
  return (
    <section
      style={{ ...toneVars(tone), ...style }}
      className={cx(
        "card-3d card-glow group relative overflow-hidden rounded-2xl border border-line bg-surface",
        className,
      )}
    >
      <div className="absolute inset-x-0 top-0 h-[3px] bg-[var(--tone)] opacity-60" />
      {turn(<>
      <header {...toggle} className={cx("flex items-center gap-2.5 px-5 pt-4", shown || flipped ? "pb-2" : "pb-4", collapsible && "cursor-pointer")}>
        {icon && (
          <span className="grid size-7 place-items-center rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]">
            {icon}
          </span>
        )}
        <h3 className="text-[13px] font-semibold tracking-wide text-[var(--tone)] uppercase">{title} {backTag}</h3>
        <div className="ml-auto">{!flipped && aside}</div>
        {!flipped && chevron}
        {flipBtn}
      </header>
      {(shown || flipped) && <div className="px-5 pb-5">{body}</div>}
      </>)}
    </section>
  );
}


export function MetaLine({ parts }: { parts: (string | null | undefined | false)[] }) {
  const items = parts.filter(Boolean) as string[];
  return (
    <div className="mt-2 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[11.5px] text-muted">
      {items.map((p, i) => (
        <span key={i} className="inline-flex items-center gap-1.5">
          {i > 0 && <span className="text-line-strong">•</span>}
          {p}
        </span>
      ))}
    </div>
  );
}

/** Abas em pílula, com ícone: a escolhida fica escura. `className` dá o fundo e a letra. */
export function PillTabs<T extends string>({
  label,
  value,
  options,
  onChange,
  small,
  className,
}: {
  label: string;
  value: T;
  options: { value: T; label: string; icon: LucideIcon }[];
  onChange: (v: T) => void;
  small?: boolean;
  className?: string;
}) {
  return (
    <div role="tablist" aria-label={label} className={cx("inline-flex shrink-0 rounded-full border border-line p-0.5", className)}>
      {options.map(({ value: v, label: text, icon: Icon }) => (
        <button
          key={v}
          type="button"
          role="tab"
          aria-selected={value === v}
          onClick={() => onChange(v)}
          className={cx(
            "inline-flex items-center rounded-full transition-colors",
            small ? "gap-1 px-2.5 py-0.5" : "gap-1.5 px-3 py-1",
            value === v ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink",
          )}
        >
          <Icon size={small ? 11 : 12} aria-hidden /> {text}
        </button>
      ))}
    </div>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  full,
  compact,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  full?: boolean;
  /** Letra e folga menores, para painéis estreitos (Ajustes). */
  compact?: boolean;
}) {
  return (
    <div className={cx("rounded-xl border border-line bg-paper p-0.5", full ? "flex w-full" : "inline-flex")}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx(
            "rounded-[10px] font-medium transition-colors",
            compact ? "min-h-6 px-0.5 py-0.5 text-[11px]" : cx("py-1 text-xs", full ? "px-1.5" : "px-2.5"),
            full && "min-w-0 flex-1 truncate",
            value === o.value ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
