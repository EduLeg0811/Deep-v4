import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, Network, Search } from "lucide-react";
import { sourceDisplayName } from "../../lib/apelidos";
import type { HybridItem } from "../../lib/hybrid";
import { sourceTone, toneVars } from "../../lib/tones";
import { useViewMode } from "../../lib/viewMode";
import { useReveal } from "../ShowMore";
import { cx, MetaLine, Pill } from "../ui";
import { commonMeta, groupListHits, listIntroKey, listRow, metaParts, readResult, resultAction, resultCard, resultSpacing } from "./shared";
import { lexicalContext, ListResultFooter, ResultBadges, UnitText } from "./unit";

/** Quantos trechos cada obra mostra antes do «Mostrar mais». */
const FIRST = 10;

/** A origem do trecho: a busca que o trouxe (e as duas, quando ele está nas duas). */
function Origin({ it }: { it: HybridItem }) {
  const both = it.lexPos != null && it.semPos != null;
  const lex = it.origin === "lexica";
  return (
    <span
      style={toneVars(both ? "olive" : lex ? "sky" : "teal")}
      className="inline-flex items-center gap-1 rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--tone)]"
      title={both ? "Achado pelas duas buscas" : lex ? "Achado pela busca léxica (o termo escrito)" : "Achado pela busca semântica (o sentido)"}
    >
      {both ? <><Search size={10} /><Network size={10} /> léxica e semântica</>
        : lex ? <><Search size={10} /> léxica{it.form ? ` · ${it.form}` : ""}</>
          : <><Network size={10} /> semântica</>}
    </span>
  );
}

interface HybridGroup {
  indexId: string;
  label: string;
  /** Os trechos da obra pela nota da fusão, com a posição de cada um na base híbrida inteira. */
  items: { it: HybridItem; rank: number }[];
}

/** Os trechos da base híbrida agrupados por obra: as obras com mais trechos primeiro (como o panorama) e, em cada
 *  uma, os trechos na ordem da fusão (`lib/hybrid.ts`). */
export function hybridGroups(items: HybridItem[]): HybridGroup[] {
  const by = new Map<string, HybridGroup>();
  items.forEach((it, i) => {
    const g = by.get(it.indexId) ?? { indexId: it.indexId, label: it.source, items: [] };
    g.items.push({ it, rank: i + 1 });
    by.set(it.indexId, g);
  });
  return [...by.values()].sort((a, b) => b.items.length - a.items.length || a.items[0].rank - b.items[0].rank);
}

/** Uma obra da base híbrida (ou da busca semântica), retrátil como o bloco da busca léxica (`SourceBlock`). */
export function HybridSourceBlock({ group, index, open, onToggle, lexRe, re, active, onRead, semantic = false }: {
  group: HybridGroup;
  /** Os trechos são só da busca semântica (aba Semântica): sem a origem e com a similaridade no cabeçalho. */
  semantic?: boolean;
  /** A posição da obra na pesquisa: dá a cor, a mesma da aba Léxica. */
  index: number;
  open: boolean;
  onToggle: () => void;
  /** O realce da léxica (o termo e as formas) e o da semântica. */
  lexRe: RegExp | null;
  re: RegExp | null;
  active?: string | null;
  onRead?: (key: string | null) => void;
}) {
  const { indexId, items } = group;
  const label = sourceDisplayName(indexId, group.label);
  const tone = sourceTone(index);
  const mode = useViewMode();
  const text = mode === "text", cards = mode === "cards";
  const { visible, footer } = useReveal(items.slice(0, FIRST), items.slice(FIRST));
  const groups = groupListHits(visible, ({ it }) => it);
  const both = items.filter(({ it }) => it.lexPos != null && it.semPos != null).length;
  const sem = items.filter(({ it }) => it.origin === "semantica").length;
  const lexOnly = items.length - sem - both;
  const best = Math.max(...items.map(({ it }) => it.similarity ?? 0));
  return (
    <section id={`${semantic ? "sem" : "hib"}-${indexId}`} style={toneVars(tone)}
      className={cx("scroll-mt-20", !text && "overflow-hidden rounded-2xl border border-line bg-surface")}>
      <button onClick={onToggle}
        className={cx("flex w-full flex-wrap items-center gap-x-3 gap-y-1 text-left",
          text ? "border-b border-dashed border-[var(--tone-bd)] px-0 py-2" : "px-5 py-3.5 hover:bg-paper/60")}>
        <span className="h-6 w-1.5 rounded-full bg-[var(--tone)] opacity-70" />
        <h3 className="font-serif text-[18px] font-semibold">{label}</h3>
        <Pill tone={tone}>{items.length} trechos</Pill>
        <span className="text-xs text-muted">
          {semantic ? `similaridade máxima ${best.toFixed(3)}`
            : [lexOnly ? `${lexOnly} da léxica` : "", both ? `${both} das duas` : "", sem ? `${sem} da semântica` : ""]
              .filter(Boolean).join(" · ")}
        </span>
        <ChevronDown size={16} className={cx("ml-auto text-muted transition-transform", open && "rotate-180")} />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25 }}
            className="overflow-hidden"
          >
            <div className={cx("lex-compact",
              text ? "pt-1 pb-2" : "border-t border-line px-5 pt-1 pb-4",
              cards && "grid gap-3 sm:grid-cols-2 xl:grid-cols-3 !pt-4")}>
              {groups.map((group) => {
                const [first] = group;
                const grouped = group.length > 1;
                const Card = grouped ? "div" : "article";
                const Row = grouped ? "article" : "div";
                const metadata = (it: HybridItem) => [label, it.title, ...metaParts(it.meta, it.indexId)];
                return (
                  <Card key={listIntroKey(first.it) ?? first.it.key}
                    {...(!grouped && readResult(first.it.key, active, onRead))}
                    className={cx(cards && resultCard, !grouped && onRead && resultAction,
                    !grouped && onRead && !cards && "lg:-mx-2 lg:px-2",
                    !grouped && active === first.it.key && "bg-[var(--tone-bg)]/70")}
                    style={cards ? undefined : resultSpacing}>
                    <div className={cx(mode === "lines" && "border-l-2 border-[var(--tone-bd)] pl-4")}>
                      {group.map(({ it, rank }) => {
                        const where = semantic ? "" : [it.lexPos != null ? `${it.lexPos}.º na léxica` : "",
                          it.semPos != null ? `${it.semPos}.º na semântica` : ""].filter(Boolean).join(" · ");
                        return (
                          <Row key={it.key} {...(grouped && readResult(it.key, active, onRead))}
                            className={cx(grouped && listRow, grouped && onRead && resultAction,
                              grouped && active === it.key && "bg-[var(--tone-bg)]/70")}>
                            {!grouped && (
                              <div className="mb-1 flex flex-wrap items-center gap-2">
                                <span className="font-serif text-[13px] font-semibold text-[var(--tone)]"
                                  title={semantic ? "A posição do trecho na busca semântica" : "A posição do trecho na base híbrida inteira"}>{rank}.º</span>
                                {!semantic && <Origin it={it} />}
                              </div>
                            )}
                            <UnitText it={it} re={it.origin === "lexica" ? lexRe : re} />
                            {!grouped && <ResultBadges item={it} context={{ ...lexicalContext(it), ...it.unit?.context }} />}
                            {!grouped && <MetaLine parts={[...metadata(it), where,
                              it.similarity != null ? `similaridade ${it.similarity.toFixed(3)}` : null]} />}
                          </Row>
                        );
                      })}
                      {grouped && <ListResultFooter parts={commonMeta(group.map(({ it }) => metadata(it)))}
                        items={group.map(({ it }) => ({ item: it, context: { ...lexicalContext(it), ...it.unit?.context } }))} />}
                    </div>
                  </Card>
                );
              })}
            </div>
            <div className={text ? "" : "px-5 pb-4"}>{footer}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
