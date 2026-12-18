import { ChevronDown, Download, ExternalLink, FilePenLine, NotebookPen, Sparkles, TriangleAlert } from "lucide-react";
import { api } from "../../lib/api";
import { titleCase } from "../../lib/text";
import { toneVars } from "../../lib/tones";
import type { Research, ResearchResult } from "../../lib/types";
import { Pill } from "../ui";

/** Cabeçalho do Caderno: termo, data, marcas da pesquisa, avisos e botões do Word. */
export function ResultsHeader({ research, result, displayTerm, onDeepResearch, onOpenCaderno, onOpenArtigo }: {
  research: Research;
  /** Resultado da consulta inteira (com vários conceitos, não o do conceito escolhido). */
  result: ResearchResult;
  displayTerm: string;
  /** Busca Corpus: promove o termo atual diretamente para o Deep Research. */
  onDeepResearch?: (term: string) => void;
  /** Busca Corpus: leva à aba Caderno para montar o Word / MEGACONS sob demanda. */
  onOpenCaderno?: () => void;
  /** Deep Research: leva à aba Artigo após a pesquisa concluir. */
  onOpenArtigo?: () => void;
}) {
  const r = result;
  const multi = r.multi;
  const warnings = r.warnings ?? [];
  const corpus = research.settings.researchMode === "corpus";
  const canArtigo = !corpus && research.status === "done" && Boolean(onOpenArtigo);
  const showActions = Boolean(r.docx || canArtigo || (corpus && (onDeepResearch || onOpenCaderno)));
  return (
    <div className="flex flex-wrap items-end gap-4">
      <div className="min-w-0 flex-1">
        <div className="mb-1 text-xs font-medium tracking-wide text-clay uppercase">
          {research.settings.researchMode === "corpus" ? "Busca Corpus" : "Caderno de Estudos"}
        </div>
        <h1 className="font-serif text-4xl font-semibold tracking-tight">{titleCase(displayTerm)}</h1>
        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-muted">
          <span>{new Date(research.createdAt).toLocaleString("pt-BR")}</span>
          {research.queued && <Pill tone="amber">na fila: aguardando outra pesquisa terminar</Pill>}
          {(r.llm?.mismatch || r.llm?.downgraded) && (
            <Pill tone="rose">modelo diferente do solicitado ({r.llm.requested})</Pill>
          )}
          {research.query !== research.term && <Pill tone="amber">léxica: {research.query}</Pill>}
          {(r.glossary?.found || !!r.corpusSense?.items.length) && <Pill tone="sage">termo técnico do corpus</Pill>}
          {multi && <Pill tone="lav">{multi.parts.length} conceitos: {multi.parts.join(" + ")}</Pill>}
          {research.settings.acepcao && (
            <span title={research.settings.acepcao}><Pill tone="sky">acepção: {research.settings.acepcao.split(":")[0]}</Pill></span>
          )}
        </div>
        {warnings.length > 0 && (
          <details className="group mt-2 text-xs">
            <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-full border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-2.5 py-0.5 text-[var(--tone-amber-fg)] [&::-webkit-details-marker]:hidden">
              <TriangleAlert size={12} />
              {warnings.length} {warnings.length === 1 ? "aviso" : "avisos"}: a pesquisa seguiu, mas com
              alguma parte incompleta
              <ChevronDown size={12} className="transition-transform group-open:rotate-180" />
            </summary>
            <ul className="mt-1.5 max-w-2xl space-y-0.5 pl-1 text-muted">
              {warnings.map((w) => (
                <li key={w}>· {w}</li>
              ))}
            </ul>
          </details>
        )}
      </div>
      {showActions && (
        <div className="flex flex-wrap gap-2">
          {corpus && onDeepResearch && (
            <button
              type="button"
              onClick={() => onDeepResearch(displayTerm)}
              title="Iniciar uma pesquisa completa (Deep Research) com este termo"
              className="inline-flex items-center gap-1.5 rounded-xl border border-clay/35 bg-clay-soft px-3 py-2 text-sm font-medium text-clay transition hover:brightness-[0.97]"
            >
              <Sparkles size={15} /> Aprofundar no Deep Research
            </button>
          )}
          {corpus && !r.docx && onOpenCaderno && research.status === "done" && (
            <button
              type="button"
              onClick={onOpenCaderno}
              title="Montar documento Word ou MEGACONS na aba Caderno"
              className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-3 py-2 text-sm font-medium text-ink-soft transition hover:bg-paper hover:text-ink"
            >
              <NotebookPen size={15} /> Exportar Word / MEGACONS
            </button>
          )}
          {canArtigo && (
            <button
              type="button"
              onClick={onOpenArtigo}
              style={toneVars("indigo")}
              title={r.artigo ? "Abrir o artigo conscienciológico gerado nesta pesquisa" : "Compilar os resultados num artigo conscienciológico completo"}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-2 text-sm font-medium text-[var(--tone)] transition hover:brightness-[0.97]"
            >
              <FilePenLine size={15} /> {r.artigo ? "Ver artigo" : "Redigir artigo"}
            </button>
          )}
          {r.docx && (
            <>
              <button
                onClick={() => api.openWord(research.id).catch(() => undefined)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-3 py-2 text-sm font-medium text-ink-soft hover:bg-paper"
              >
                <ExternalLink size={15} /> Abrir no Word
              </button>
              <a
                href={api.docxUrl(research.id)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-clay px-3.5 py-2 text-sm font-medium text-white shadow-sm hover:brightness-105"
              >
                <Download size={15} /> Baixar .docx
              </a>
            </>
          )}
        </div>
      )}
    </div>
  );
}
