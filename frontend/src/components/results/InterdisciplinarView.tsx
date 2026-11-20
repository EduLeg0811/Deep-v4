import { motion } from "motion/react";
import {
  Atom,
  BookOpen,
  Brain,
  Compass,
  Globe2,
  GraduationCap,
  HeartPulse,
  Layers,
  Orbit,
  Quote,
  Scale,
  Sparkles,
  Users,
  type LucideIcon,
} from "lucide-react";
import { MODULE_TONES } from "../../lib/tones";
import type { InterAreaBlock } from "../../lib/types";
import { cx, Markdown, ToneCard } from "../ui";

const DOMAIN_ICON: Record<string, LucideIcon> = {
  conscienciologia: Orbit,
  direito_etica: Scale,
  filosofia: Compass,
  psicologia_mente: Brain,
  neuro_saude: HeartPulse,
  ciencias_sociais: Users,
  educacao: GraduationCap,
  espiritualidade: Sparkles,
  ciencias_exatas_sistemas: Atom,
  artes_linguagem: BookOpen,
  interdisciplinar: Layers,
};

const AXIS_LABEL: Record<string, string> = {
  conscienciologia: "Referência no corpus",
  nucleo: "Disciplina-núcleo",
  filosofia_tradicoes: "Filosofia e tradições",
  ciencias_humanas_naturais: "Ciências correlatas",
  fronteiras: "Fronteira contemporânea",
};

function areaIcon(block: InterAreaBlock): LucideIcon {
  if (block.macrodominio && DOMAIN_ICON[block.macrodominio]) return DOMAIN_ICON[block.macrodominio];
  const low = block.area.toLowerCase();
  if (low.startsWith("conscienciolog")) return Orbit;
  if (low.includes("direit") || low.includes("étic") || low.includes("etic") || low.includes("justiç")) return Scale;
  if (low.includes("psicol") || low.includes("mente") || low.includes("cognit")) return Brain;
  if (low.includes("neuro") || low.includes("psiquiat") || low.includes("saúd") || low.includes("medicin")) return HeartPulse;
  if (low.includes("filosof") || low.includes("fenomenolog")) return Compass;
  if (low.includes("educa") || low.includes("pedagog")) return GraduationCap;
  if (low.includes("sociol") || low.includes("antrop") || low.includes("polít")) return Users;
  if (low.includes("espirit") || low.includes("budis") || low.includes("relig") || low.includes("teol")) return Sparkles;
  if (low.includes("físic") || low.includes("sistem") || low.includes("biolog") || low.includes("ecolog")) return Atom;
  if (low.includes("art") || low.includes("ling") || low.includes("liter")) return BookOpen;
  return Globe2;
}

function firstSentence(text?: string): string {
  const clean = (text ?? "").replace(/\[T\d+\]/g, "").trim();
  if (!clean) return "";
  const m = clean.match(/^(.+?[.!?])(?:\s|$)/);
  const s = m ? m[1] : clean;
  return s.length > 200 ? s.slice(0, 197).trimEnd() + "…" : s;
}

export function interAreaAnchor(idx: number): string {
  return `inter-area-${idx}`;
}

export function visibleInterAreas(areas?: InterAreaBlock[]): InterAreaBlock[] {
  return (areas ?? []).filter(
    (it) => it.eixo !== "conscienciologia" && !it.area.trim().toLowerCase().startsWith("conscienciolog"),
  );
}

/** Síntese dentro do card «Relações Interdisciplinares»: lista objetiva das áreas analisadas, clicável para rolar até o card próprio de cada uma. */
export function InterdisciplinarSummary({
  areas,
  onResearch,
}: {
  areas: InterAreaBlock[];
  onResearch?: (term: string) => void;
}) {
  const list = visibleInterAreas(areas);
  if (!list.length) return null;
  const scrollToArea = (idx: number) => {
    document.getElementById(interAreaAnchor(idx))?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  return (
    <div className="space-y-3">
      <p className="text-[12.5px] text-muted">
        {list.length} {list.length === 1 ? "área analisada" : "áreas analisadas"} — clique em uma área para ir direto ao card correspondente abaixo.
      </p>
      <ol className="divide-y divide-[var(--line)]">
        {list.map((it, idx) => {
          const Icon = areaIcon(it);
          const axis = it.eixo ? AXIS_LABEL[it.eixo] : "";
          const summary = it.sintese || firstSentence(it.conceitos_analogos || it.aproximacoes);
          return (
            <li key={`${idx}-${it.area}`} className="py-2.5 first:pt-0 last:pb-0">
              <div className="flex items-start gap-2.5">
                <button
                  type="button"
                  onClick={() => scrollToArea(idx)}
                  title={`Ir para o card de ${it.area}`}
                  className="mt-0.5 inline-flex size-6 shrink-0 items-center justify-center rounded-md border border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)] transition-transform hover:scale-105"
                >
                  <Icon size={13} />
                </button>
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                    <span className="font-sans text-[11px] font-semibold tabular-nums text-muted">
                      {String(idx + 1).padStart(2, "0")}.
                    </span>
                    <button
                      type="button"
                      onClick={() => scrollToArea(idx)}
                      className="text-left font-serif text-[14.5px] font-semibold text-ink underline-offset-4 hover:text-[var(--tone)] hover:underline"
                    >
                      {it.area}
                    </button>
                    {it.equivalente && (
                      <button
                        type="button"
                        onClick={() => onResearch?.(it.equivalente!)}
                        title={onResearch ? `Pesquisar «${it.equivalente}»` : undefined}
                        className={cx(
                          "rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--tone)]",
                          onResearch && "hover:underline decoration-dotted underline-offset-2",
                        )}
                      >
                        {it.equivalente}
                      </button>
                    )}
                    {axis && (
                      <span className="text-[11px] text-muted">· {axis}</span>
                    )}
                  </div>
                  {summary && (
                    <p className="text-[13px] leading-snug text-ink-soft">{summary}</p>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** Corpo detalhado de uma área específica dentro do seu card próprio. */
function InterdisciplinarAreaBody({
  it,
  onResearch,
}: {
  it: InterAreaBlock;
  onResearch?: (term: string) => void;
}) {
  return (
    <div className="space-y-3.5">
      {it.conceitos_analogos && (
        <div>
          <h5 className="mb-1 text-[11.5px] font-semibold tracking-wide text-[var(--tone)] uppercase">
            Conceitos análogos na área
          </h5>
          <Markdown onResearch={onResearch}>{it.conceitos_analogos}</Markdown>
        </div>
      )}

      {(it.aproximacoes || it.distincoes) && (
        <div className="grid gap-3 md:grid-cols-2">
          {it.aproximacoes && (
            <div className="rounded-xl border border-[var(--line)] bg-surface/50 px-3.5 py-2.5">
              <h5 className="mb-1 text-[11.5px] font-semibold tracking-wide text-[var(--tone-sage-fg)] uppercase">
                Aproximações com a Conscienciologia
              </h5>
              <Markdown onResearch={onResearch}>{it.aproximacoes}</Markdown>
            </div>
          )}
          {it.distincoes && (
            <div className="rounded-xl border border-[var(--line)] bg-surface/50 px-3.5 py-2.5">
              <h5 className="mb-1 text-[11.5px] font-semibold tracking-wide text-[var(--tone-amber-fg)] uppercase">
                Distinções paradigmáticas
              </h5>
              <Markdown onResearch={onResearch}>{it.distincoes}</Markdown>
            </div>
          )}
        </div>
      )}

      {!!it.autores?.length && (
        <div>
          <h5 className="mb-1.5 text-[11.5px] font-semibold tracking-wide text-muted uppercase">
            Principais autores
          </h5>
          <ul className="space-y-1">
            {it.autores.map((a, i) => (
              <li key={i} className="prose-cons flex items-baseline gap-2 text-[13.5px]">
                <span aria-hidden className="text-muted">•</span>
                <span>
                  <strong className="font-semibold text-ink">{a.nome}</strong>
                  {a.contribuicao ? ` — ${a.contribuicao}` : ""}{" "}
                  <SourceLink url={a.fonte} />
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!!it.obras?.length && (
        <div>
          <h5 className="mb-1.5 text-[11.5px] font-semibold tracking-wide text-muted uppercase">
            Principais obras
          </h5>
          <div className="flex flex-wrap gap-1.5">
            {it.obras.map((o, i) => (
              <span
                key={i}
                className="inline-flex items-baseline gap-1.5 rounded-lg border border-[var(--line)] bg-surface px-2.5 py-1 text-[12.5px] text-ink-soft"
              >
                <em className="not-italic font-medium text-ink">{o.titulo}</em>
                {o.ano && <span className="text-[11px] tabular-nums text-muted">({o.ano})</span>}
                <SourceLink url={o.fonte} />
              </span>
            ))}
          </div>
        </div>
      )}

      {!!it.citacoes?.length && (
        <div>
          <h5 className="mb-1.5 flex items-center gap-1.5 text-[11.5px] font-semibold tracking-wide text-muted uppercase">
            <Quote size={12} /> Citações ipsis litteris
          </h5>
          <div className="space-y-2">
            {it.citacoes.map((c, i) => (
              <blockquote
                key={i}
                className="rounded-r-lg border-l-2 border-[var(--tone-bd)] bg-[var(--tone-bg)]/45 px-3 py-2 text-[13.5px] leading-relaxed text-ink"
              >
                <p className="italic">“{c.texto}”</p>
                {(c.autor || c.obra_ano || c.localizador || c.fonte) && (
                  <footer className="mt-1 text-[11.5px] not-italic text-muted">
                    <Markdown>{[c.autor, c.obra_ano, c.localizador].filter(Boolean).join(", ")}</Markdown>
                    <SourceLink url={c.fonte} />
                  </footer>
                )}
              </blockquote>
            ))}
          </div>
        </div>
      )}

      {it.pontes && (
        <div>
          <h5 className="mb-1 text-[11.5px] font-semibold tracking-wide text-muted uppercase">
            Pontes de pesquisa
          </h5>
          <Markdown onResearch={onResearch}>{it.pontes}</Markdown>
        </div>
      )}
    </div>
  );
}

function SourceLink({ url }: { url?: string }) {
  return url?.startsWith("https://")
    ? <a className="underline" href={url} target="_blank" rel="noreferrer">Fonte</a>
    : null;
}

/** Um card próprio para cada área interdisciplinar analisada. */
export function InterdisciplinarAreaCards({
  areas,
  onResearch,
}: {
  areas: InterAreaBlock[];
  onResearch?: (term: string) => void;
}) {
  const list = visibleInterAreas(areas);
  if (!list.length) return null;
  const tone = MODULE_TONES.especialidades;
  return (
    <>
      {list.map((it, idx) => {
        const Icon = areaIcon(it);
        const axis = it.eixo ? AXIS_LABEL[it.eixo] : "";
        return (
          <motion.div
            key={`${idx}-${it.area}`}
            id={interAreaAnchor(idx)}
            className="scroll-mt-16"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: Math.min(idx + 2, 12) * 0.04 }}
          >
            <ToneCard
              tone={tone}
              icon={<Icon size={14} />}
              title={`${String(idx + 1).padStart(2, "0")}. ${it.area}`}
              collapsible
              aside={
                <span className="flex flex-wrap items-center justify-end gap-1.5">
                  {it.equivalente && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onResearch?.(it.equivalente!);
                      }}
                      title={onResearch ? `Pesquisar «${it.equivalente}»` : undefined}
                      className={cx(
                        "rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--tone)]",
                        onResearch && "hover:underline decoration-dotted underline-offset-2",
                      )}
                    >
                      Equivalente: {it.equivalente}
                    </button>
                  )}
                  {axis && <span className="text-[11px] text-muted">{axis}</span>}
                </span>
              }
            >
              <InterdisciplinarAreaBody it={it} onResearch={onResearch} />
            </ToneCard>
          </motion.div>
        );
      })}
    </>
  );
}
