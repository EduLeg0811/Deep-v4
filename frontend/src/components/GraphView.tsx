import { AnimatePresence, motion } from "motion/react";
import { forceCollide, forceRadial } from "d3-force";
import { CircleDot, Eye, EyeOff, GitMerge, List, LocateFixed, Pause, Play, Tag } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D, { type ForceGraphMethods } from "react-force-graph-2d";
import { api } from "../lib/api";
import type { GraphData, GraphLink, GraphNode } from "../lib/types";
import { cx } from "./ui";

import { Loader } from "./graph/Loader";
import { NodePanel, type NodeRelation } from "./graph/NodePanel";
import { TermsCard } from "./graph/TermsCard";
import { alpha, CLUSTER_TONES, DENSITY_MIN, densitySubset, GRAPH_BOTTOM_GAP, GRAPH_MIN_H, idOf, MAX_MIN_WEIGHT, PANEL_W, radius, rankByRelevance, KIND_LABEL, KINDS, readTones, RELATION, RELATIONS, RING_RADIUS, type L, type N } from "./graph/util";

const esc = (s: string) => s.replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch] ?? ch);

/** Dica ao passar o mouse numa ligação: a frase da relação e o trecho que a mostra. */
function linkTip(l: GraphLink): string {
  const r = RELATION[l.relation ?? ""];
  const s = l.source as unknown as N, t = l.target as unknown as N;
  if (!r || typeof s !== "object" || typeof t !== "object") return "";
  const ev = l.evidence?.text ? `<div style="margin-top:4px;font-style:italic;opacity:.8">«${esc(l.evidence.text)}»</div>` : "";
  return `<div style="max-width:320px;white-space:normal;line-height:1.35"><b>${esc(t.label)}</b> ${r.verb} <b>${esc(s.label)}</b>${ev}</div>`;
}

// ---------------------------------------------------------------------------
export function GraphView({ researchId, onResearch, allSources = [], selectedIds = [] }: {
  researchId: string;
  onResearch?: (term: string) => void;
  allSources?: { indexId: string; label: string }[];
  /** Obras escolhidas na pesquisa (vazio = corpus inteiro). */
  selectedIds?: string[];
}) {
  const [status, setStatus] = useState<"loading" | "running" | "done" | "error">("loading");
  const [message, setMessage] = useState("Preparando…");
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<GraphData | null>(null);
  const [hover, setHover] = useState<N | null>(null);
  const [selected, setSelected] = useState<N | null>(null);
  const [hiddenClusters, setHiddenClusters] = useState<Set<number>>(new Set());
  const [hiddenRelations, setHiddenRelations] = useState<Set<string>>(new Set());
  const [hiddenKinds, setHiddenKinds] = useState<Set<string>>(new Set());
  const [termsOpen, setTermsOpen] = useState(true);
  // altura do grafo: o que sobra da tela abaixo do cabeçalho/abas (sem forçar barra de rolagem vertical)
  const rowRef = useRef<HTMLDivElement>(null);
  const [rowH, setRowH] = useState<number | null>(null);
  useEffect(() => {
    const fit = () => {
      const el = rowRef.current;
      const sc = el?.closest("main");
      if (!el || !sc) return;
      const top = el.getBoundingClientRect().top - sc.getBoundingClientRect().top + sc.scrollTop;
      const h = Math.max(GRAPH_MIN_H, Math.floor(sc.clientHeight - top - GRAPH_BOTTOM_GAP));
      setRowH((prev) => (prev === h ? prev : h));
    };
    fit();
    const ro = new ResizeObserver(fit);
    const sc = rowRef.current?.closest("main");
    if (sc) ro.observe(sc);
    if (rowRef.current?.parentElement) ro.observe(rowRef.current.parentElement);
    window.addEventListener("resize", fit);
    return () => { ro.disconnect(); window.removeEventListener("resize", fit); };
  }, []);
  // obras efetivamente usadas no grafo (ids vazios = corpus inteiro → null)
  const usedSources = useMemo(() => {
    const ids = data?.meta.sourceIds ?? [];
    if (!ids.length) return null;
    const label = new Map(allSources.map((s) => [s.indexId, s.label]));
    return ids.map((id) => label.get(id) ?? id);
  }, [data, allSources]);
  // abrir/fechar a lista muda a largura da tela do grafo: reenquadra depois da transição
  useEffect(() => {
    const t = setTimeout(() => {
      if (fitted.current) fgRef.current?.zoomToFit(500, 70);
    }, 350);
    return () => clearTimeout(t);
  }, [termsOpen]);
  const [minWeight, setMinWeight] = useState(0);
  const [maxNodes, setMaxNodes] = useState<number | null>(null); // null = todos os termos
  const [labels, setLabels] = useState(true);
  const [paused, setPaused] = useState(false);
  const [expanding, setExpanding] = useState(false);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "stale" | "error" | "nothing">("idle");
  const [expandError, setExpandError] = useState<string | null>(null);
  const [tones, setTones] = useState(readTones);
  const [size, setSize] = useState({ w: 800, h: 600 });
  const boxRef = useRef<HTMLDivElement>(null);
  const fgRef = useRef<ForceGraphMethods<N, L> | undefined>(undefined);
  const fitted = useRef(false);
  const pinCenter = useRef<{ x: number; y: number } | null>(null);
  const pinTimer = useRef<number | undefined>(undefined);
  const loadSeq = useRef(0); // cada carga tem um número; respostas de uma carga anterior são descartadas

  // tema claro/escuro → recarrega as cores
  useEffect(() => {
    const obs = new MutationObserver(() => setTones(readTones()));
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => obs.disconnect();
  }, []);

  // ao mudar a largura com um termo "preso" (painel abrindo/fechando), recentraliza nele
  useEffect(() => {
    const c = pinCenter.current;
    if (c) fgRef.current?.centerAt(c.x, c.y);
  }, [size.w]);

  // tamanho do canvas acompanha o contêiner
  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [status]);

  const [wideRun, setWideRun] = useState(false); // a construção em andamento é no corpus inteiro?
  // antes de uma nova carga: sem erro, seleção nem estado do .docx da anterior
  const reset = (wide: boolean) => { setWideRun(wide); setError(null); setSelected(null); setSaveState("idle"); };
  // carrega ou constrói o grafo (com acompanhamento do progresso)
  const load = useCallback(async (rebuild = false, wide = false) => {
    const seq = ++loadSeq.current;
    const stale = () => seq !== loadSeq.current; // trocou de pesquisa (ou nova carga) no meio do caminho
    // marca (não é estado de tela): a próxima parada da simulação ajusta o zoom
    // eslint-disable-next-line react-hooks/immutability
    fitted.current = false;
    let st = rebuild ? await api.buildGraph(researchId, true, wide) : await api.graph(researchId);
    if (stale()) return;
    if (st.status === "none") st = await api.buildGraph(researchId, false);
    let restarted = false;
    while (st.status === "running") {
      if (stale()) return;
      setStatus("running");
      setMessage(st.message || "Processando…");
      await new Promise((r) => setTimeout(r, 1200));
      st = await api.graph(researchId);
      if (st.status === "none" && !restarted) {
        // o backend reiniciou durante a geração (o estado do job fica só em memória): recomeça uma vez
        restarted = true;
        st = await api.buildGraph(researchId, false);
      }
    }
    if (stale()) return;
    if (st.docxStale) setSaveState("stale");
    if (st.status === "done" && st.graph) {
      const g = st.graph;
      // nós nascem no centro e "explodem" para seus anéis
      // com vários conceitos há várias raízes: ficam lado a lado, no centro; com um só, ele fica no meio
      const roots = g.nodes.filter((n) => n.level === 0);
      const nodes = g.nodes.map((n): N => {
        const y = (Math.random() - 0.5) * 20;
        if (n.level !== 0) return { ...n, x: (Math.random() - 0.5) * 20, y };
        const fx = (roots.indexOf(n) - (roots.length - 1) / 2) * 260;
        return { ...n, x: fx, y, fx, fy: 0 };
      });
      setData({ ...g, nodes, links: [...g.links] });
      setStatus("done");
    } else {
      setStatus("error");
      setError(st.error || "Não foi possível gerar o grafo.");
    }
  }, [researchId]);

  const [shownId, setShownId] = useState(researchId);
  if (shownId !== researchId) { setShownId(researchId); setData(null); setStatus("loading"); reset(false); }  // outra pesquisa
  useEffect(() => {
    const seq = loadSeq.current + 1; // número que esta carga vai receber
    load().catch((e) => {
      if (seq !== loadSeq.current) return;
      setStatus("error");
      setError((e as Error).message);
    });
    return () => {
      // contador (não é nó do DOM): ler o valor no momento da limpeza é justamente a intenção
      // eslint-disable-next-line react-hooks/exhaustive-deps
      loadSeq.current++; // desmontou ou trocou de pesquisa: a carga em andamento para de atualizar a tela
    };
  }, [load]);

  // forças: anéis radiais + colisão + molas proporcionais à força da ligação
  useEffect(() => {
    const fg = fgRef.current;
    if (!fg || !data) return;
    fg.d3Force("charge")?.strength(-260);
    const link = fg.d3Force("link");
    link?.distance((l: L) => {
      const a = l.source as N, b = l.target as N;
      const t = (l as GraphLink).type;
      if (t === "relação") return a.level === 0 || b.level === 0 ? 85 : 110;  // a relação fica entre as raízes
      return t === "cruzada" ? 150 : 60 + 70 * Math.abs((a.level ?? 1) - (b.level ?? 0));
    });
    link?.strength((l: L) => {
      const t = (l as GraphLink).type, w = (l as GraphLink).weight ?? 0.5;
      return t === "relação" ? 0.12 + 0.6 * w : 0.08 + 0.5 * w * (t === "cruzada" ? 0.4 : 1);
    });
    fg.d3Force("radial", forceRadial<N>((n) => RING_RADIUS[Math.min(n.level ?? 1, 3)], 0, 0).strength((n) => (n.bridge ? 0.02 : 0.32)));
    fg.d3Force("collide", forceCollide<N>((n) => radius(n) + (labels ? 14 : 6)));
    fg.d3ReheatSimulation();
  }, [data, labels]);

  const neighbors = useMemo(() => {
    const m = new Map<string, Set<string>>();
    for (const l of data?.links ?? []) {
      const a = idOf(l.source as string | N), b = idOf(l.target as string | N);
      if (!m.has(a)) m.set(a, new Set());
      if (!m.has(b)) m.set(b, new Set());
      m.get(a)!.add(b);
      m.get(b)!.add(a);
    }
    return m;
  }, [data]);

  const focus = hover ?? selected;
  const focusSet = useMemo(() => {
    if (!focus) return null;
    const s = new Set<string>([String(focus.id)]);
    neighbors.get(String(focus.id))?.forEach((x) => s.add(x));
    return s;
  }, [focus, neighbors]);

  const colorOf = useCallback((n: GraphNode) => {
    if (n.level === 0) return tones.root;
    return tones.clusters[((n.cluster ?? 0) % CLUSTER_TONES.length + CLUSTER_TONES.length) % CLUSTER_TONES.length];
  }, [tones]);

  const ranked = useMemo(() => (data ? rankByRelevance(data.nodes) : []), [data]);
  const densitySet = useMemo(() => {
    if (maxNodes == null || maxNodes >= ranked.length) return null;
    const keep = densitySubset(ranked, maxNodes);
    if (selected) keep.add(String(selected.id)); // o termo escolhido nunca some
    return keep;
  }, [ranked, maxNodes, selected]);

  // tipo oculto: some o termo e os que saem dele no anel 2 (como na densidade, sem nós soltos)
  const kindOf = useMemo(() => new Map((data?.nodes ?? []).map((n) => [String(n.id), n.kind ?? ""])), [data]);
  const kindHidden = useCallback(
    (n: GraphNode) => hiddenKinds.has(n.kind ?? "") || (!!n.parent && hiddenKinds.has(kindOf.get(String(n.parent)) ?? "")),
    [hiddenKinds, kindOf],
  );

  const visibleNode = useCallback(
    (n: N) => n.level === 0 || (!hiddenClusters.has(n.cluster ?? 0) && !kindHidden(n)
      && (!densitySet || densitySet.has(String(n.id)))),
    [hiddenClusters, kindHidden, densitySet],
  );

  // densidade mudou (e o slider parou): reenquadra nos termos visíveis, se nenhum termo estiver aberto
  useEffect(() => {
    if (!fitted.current) return;
    const t = setTimeout(() => {
      if (!selected) fgRef.current?.zoomToFit(500, 70, visibleNode);
    }, 450);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [maxNodes]);
  const visibleLink = useCallback((l: L) => {
    const a = l.source as N, b = l.target as N;
    if (typeof a !== "object" || typeof b !== "object") return true;
    const rel = (l as GraphLink).relation;
    return visibleNode(a) && visibleNode(b) && ((l as GraphLink).weight ?? 1) >= minWeight && !(rel && hiddenRelations.has(rel));
  }, [visibleNode, minWeight, hiddenRelations]);

  const isLinkFocused = (l: L) => !!focus && (idOf(l.source as N) === String(focus.id) || idOf(l.target as N) === String(focus.id));

  // -- desenho dos nós ---------------------------------------------------------
  const drawNode = useCallback((node: N, ctx: CanvasRenderingContext2D, scale: number) => {
    const n = node as GraphNode & N;
    const r = radius(n);
    const c = colorOf(n);
    const x = node.x ?? 0, y = node.y ?? 0;
    const dimmed = focusSet && !focusSet.has(String(n.id));
    const isSel = selected && selected.id === n.id;
    ctx.save();
    ctx.globalAlpha = dimmed ? 0.16 : 1;

    if (n.level === 0) {  // anéis pulsantes do termo central
      const t = (performance.now() % 2600) / 2600;
      for (const k of [0, 0.5]) {
        const p = (t + k) % 1;
        ctx.beginPath();
        ctx.arc(x, y, r + 4 + p * 30, 0, 2 * Math.PI);
        ctx.strokeStyle = alpha(c.fg, 0.45 * (1 - p));
        ctx.lineWidth = 1.5 / Math.max(scale, 0.6);
        ctx.stroke();
      }
    }

    ctx.shadowColor = alpha(c.fg, 0.55);
    ctx.shadowBlur = (isSel || focus?.id === n.id ? 26 : n.level === 0 ? 22 : 10);
    const g = ctx.createRadialGradient(x - r * 0.35, y - r * 0.4, r * 0.15, x, y, r);
    g.addColorStop(0, alpha(c.bg, 0.95));
    g.addColorStop(0.55, alpha(c.fg, 0.8));
    g.addColorStop(1, c.fg);
    ctx.beginPath();
    ctx.arc(x, y, r, 0, 2 * Math.PI);
    ctx.fillStyle = g;
    ctx.fill();
    ctx.shadowBlur = 0;
    if (n.bridge && n.level > 0) {  // ponte entre os conceitos: anel duplo
      ctx.beginPath();
      ctx.arc(x, y, r + 3.2, 0, 2 * Math.PI);
      ctx.strokeStyle = alpha(c.fg, 0.75);
      ctx.lineWidth = 1.6 / Math.max(scale * 0.8, 0.6);
      ctx.stroke();
    }
    ctx.lineWidth = (isSel ? 2.5 : 1.4) / Math.max(scale * 0.8, 0.6);
    ctx.strokeStyle = isSel ? tones.ink : alpha(tones.surface, 0.9);
    ctx.stroke();

    const showLabel = labels && (n.level <= 1 || n.bridge || scale > 1.25 || (focusSet?.has(String(n.id)) ?? false));
    if (showLabel) {
      const size = (n.level === 0 ? 15 : n.level === 1 ? 11.5 : 10) / Math.max(Math.min(scale, 2.2), 0.7);
      ctx.font = `${n.level === 0 ? 650 : 520} ${size}px "Inter Variable", system-ui, sans-serif`;
      const text = n.label;
      const w = ctx.measureText(text).width;
      const ty = y + r + size * 0.95;
      ctx.fillStyle = alpha(tones.surface, n.level === 0 ? 0.92 : 0.78);
      const padX = size * 0.45, h = size * 1.35;
      ctx.beginPath();
      ctx.roundRect(x - w / 2 - padX, ty - h / 2, w + padX * 2, h, h / 2);
      ctx.fill();
      ctx.fillStyle = n.level === 0 ? c.fg : tones.ink;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(text, x, ty + size * 0.04);
      // termo central: sinônimos fundidos logo abaixo, discretos
      if (n.level === 0 && n.aliases?.length) {
        const s2 = size * 0.62;
        ctx.font = `italic 450 ${s2}px "Inter Variable", system-ui, sans-serif`;
        ctx.fillStyle = alpha(tones.muted, 0.95);
        ctx.fillText(`também: ${n.aliases.join(" · ")}`, x, ty + h * 0.5 + s2 * 0.9);
      }
    }
    ctx.restore();
  }, [colorOf, focusSet, focus, selected, labels, tones]);

  // tipo da ligação escrito no meio do traço, só nas ligações do termo em foco (com todas, o grafo vira um borrão)
  const drawLinkLabel = useCallback((link: L, ctx: CanvasRenderingContext2D, scale: number) => {
    const l = link as GraphLink & L;
    const r = RELATION[l.relation ?? ""];
    const a = l.source as N, b = l.target as N;
    if (!r || !labels || !focus || typeof a !== "object" || typeof b !== "object") return;
    if (idOf(a) !== String(focus.id) && idOf(b) !== String(focus.id)) return;
    const x = ((a.x ?? 0) + (b.x ?? 0)) / 2, y = ((a.y ?? 0) + (b.y ?? 0)) / 2;
    const size = 9.5 / Math.max(Math.min(scale, 2.2), 0.7);
    ctx.save();
    ctx.font = `600 ${size}px "Inter Variable", system-ui, sans-serif`;
    const w = ctx.measureText(r.short).width, padX = size * 0.5, h = size * 1.45;
    ctx.fillStyle = alpha(tones.surface, 0.92);
    ctx.strokeStyle = alpha(colorOf(focus).fg, 0.55);
    ctx.lineWidth = 0.8 / Math.max(scale, 0.6);
    ctx.beginPath();
    ctx.roundRect(x - w / 2 - padX, y - h / 2, w + padX * 2, h, h / 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = colorOf(focus).fg;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(r.short, x, y + size * 0.04);
    ctx.restore();
  }, [focus, labels, tones, colorOf]);

  const paintPointer = useCallback((node: N, color: string, ctx: CanvasRenderingContext2D) => {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(node.x ?? 0, node.y ?? 0, radius(node as GraphNode) + 4, 0, 2 * Math.PI);
    ctx.fill();
  }, []);

  // -- interações ------------------------------------------------------------
  const selectNode = (n: N | null) => {
    setSelected(n);
    if (n && fgRef.current) {
      fgRef.current.centerAt(n.x, n.y, 700);
      fgRef.current.zoom(Math.max(fgRef.current.zoom(), 1.8), 700);
    }
    // enquanto a coluna do painel abre ou fecha, a tela muda de largura: segura o enquadramento no termo
    const target = n ?? selected;
    if (target) {
      pinCenter.current = { x: target.x ?? 0, y: target.y ?? 0 };
      window.clearTimeout(pinTimer.current);
      pinTimer.current = window.setTimeout(() => (pinCenter.current = null), 700);
    }
  };

  const expand = async () => {
    if (!selected || !data) return;
    setExpanding(true);
    setExpandError(null);
    try {
      const res = await api.expandGraph(
        selected.label,
        data.nodes.map((n) => String(n.id)),
        researchId,
        Object.fromEntries(data.nodes.map((n) => [String(n.id), n.label])),
        data.meta.sourceIds, // as mesmas obras do grafo (grafos antigos, sem o campo: corpus inteiro)
      );
      // vizinhos que são sinônimos de termos já no grafo viram "também chamado" desses termos
      const aliasesFor = res.aliasesFor ?? {};
      let aliasAdded = false;
      data.nodes.forEach((n) => {
        const extra = aliasesFor[String(n.id)];
        if (extra?.length) {
          n.aliases = [...new Set([...(n.aliases ?? []), ...extra])];
          aliasAdded = true;
        }
      });
      const sx = selected.x ?? 0, sy = selected.y ?? 0;
      const level = Math.min((selected.level ?? 1) + 1, 3);
      const newNodes = res.nodes.map((n) => ({
        ...n, level, cluster: selected.cluster ?? 0, x: sx + (Math.random() - 0.5) * 30, y: sy + (Math.random() - 0.5) * 30,
      })) as N[];
      const existing = new Set(data.links.map((l) => [idOf(l.source as unknown as N), idOf(l.target as unknown as N)].sort().join("|")));
      const newLinks = res.links.filter((l) => !existing.has([l.source, l.target].sort().join("|")));
      const deg = new Map<string, number>();
      newLinks.forEach((l) => [l.source, l.target].forEach((id) => deg.set(String(id), (deg.get(String(id)) ?? 0) + 1)));
      data.nodes.forEach((n) => { if (deg.has(String(n.id))) n.degree = (n.degree ?? 0) + (deg.get(String(n.id)) ?? 0); });
      newNodes.forEach((n) => { n.degree = deg.get(String(n.id)) ?? 1; });
      if (!newNodes.length && !newLinks.length && !aliasAdded) {
        setSaveState("nothing");
        return;
      }
      const next: GraphData = {
        ...data,
        nodes: [...data.nodes, ...newNodes],
        links: [...data.links, ...newLinks],
        meta: {
          ...data.meta,
          expansions: [...(data.meta.expansions ?? []), selected.label],
          warnings: [...new Set([...(data.meta.warnings ?? []), ...(res.warnings ?? [])])],
        },
      };
      setData(next);
      await persist(next);
    } catch (e) {
      setExpandError((e as Error).message || "falha na expansão");
    } finally {
      setExpanding(false);
    }
  };

  /** Grava o grafo (com as expansões) junto com a pesquisa; o backend regera imagem e .docx. */
  const persist = async (g: GraphData) => {
    setSaveState("saving");
    try {
      const res = await api.saveGraph(researchId, {
        ...g,
        nodes: g.nodes.map(({ x: _x, y: _y, vx: _vx, vy: _vy, fx: _fx, fy: _fy, index: _i, ...rest }: N) => rest),
        links: g.links.map((l) => ({
          source: idOf(l.source as unknown as N),
          target: idOf(l.target as unknown as N),
          weight: l.weight,
          type: l.type,
          ...(l.relation ? { relation: l.relation, evidence: l.evidence } : {}),
        })),
      });
      setSaveState(res.docxStale ? "stale" : "saved");
    } catch {
      setSaveState("error");
    }
  };

  const clusterCounts = useMemo(() => {
    const m = new Map<number, number>();
    data?.nodes.forEach((n) => n.level > 0 && m.set(n.cluster ?? 0, (m.get(n.cluster ?? 0) ?? 0) + 1));
    return m;
  }, [data]);

  // ligações do termo aberto no painel, com o vizinho e o sentido da frase («destino <relação> origem»)
  const selRelations = useMemo<NodeRelation[]>(() => {
    if (!selected || !data) return [];
    const sid = String(selected.id);
    const byId = new Map(data.nodes.map((n) => [String(n.id), n as N]));
    const out: NodeRelation[] = [];
    const seen = new Set<string>();
    for (const l of data.links) {
      const a = idOf(l.source as unknown as N), b = idOf(l.target as unknown as N);
      if (a !== sid && b !== sid) continue;
      const other = a === sid ? b : a;
      const nb = byId.get(other);
      if (!nb || seen.has(other)) continue;
      seen.add(other);
      out.push({ node: nb, link: l, subject: b === other });
    }
    return out;
  }, [selected, data]);

  const kindCounts = useMemo(() => {
    const m = new Map<string, number>();
    data?.nodes.forEach((n) => n.level > 0 && n.kind && m.set(n.kind, (m.get(n.kind) ?? 0) + 1));
    return KINDS.filter((k) => m.has(k.key)).map((k) => ({ ...k, count: m.get(k.key) ?? 0 }));
  }, [data]);

  const relationCounts = useMemo(() => {
    const m = new Map<string, number>();
    data?.links.forEach((l) => l.relation && m.set(l.relation, (m.get(l.relation) ?? 0) + 1));
    return RELATIONS.filter((r) => m.has(r.key)).map((r) => ({ ...r, count: m.get(r.key) ?? 0 }));
  }, [data]);

  // -------------------------------------------------------------------------
  return (
    <div ref={rowRef} className="flex gap-3" style={{ height: rowH ?? "max(560px, calc(100vh - 300px))" }}>
      {/* lista de termos (pills + busca): coluna própria à esquerda do grafo */}
      <AnimatePresence initial={false}>
        {data && termsOpen && status === "done" && (
          <TermsCard
            usedSources={usedSources}
            nodes={data.nodes as N[]}
            selectedId={selected ? String(selected.id) : null}
            colorOf={colorOf}
            hiddenClusters={hiddenClusters}
            kindHidden={kindHidden}
            densitySet={densitySet}
            onPick={(n) => {
              if (n.level !== 0 && hiddenClusters.has(n.cluster ?? 0)) {
                setHiddenClusters((s) => {
                  const nx = new Set(s);
                  nx.delete(n.cluster ?? 0);
                  return nx;
                });
              }
              if (n.level !== 0 && kindHidden(n)) {  // o tipo dele (ou o do termo de onde ele sai) volta a aparecer
                setHiddenKinds((s) => {
                  const nx = new Set(s);
                  nx.delete(n.kind ?? "");
                  nx.delete(kindOf.get(String(n.parent)) ?? "");
                  return nx;
                });
              }
              selectNode(n);
            }}
            onHover={setHover}
            onClose={() => setTermsOpen(false)}
          />
        )}
      </AnimatePresence>
    <div
      className="relative min-w-0 flex-1 overflow-hidden rounded-3xl border border-line bg-surface"
      style={{
        backgroundImage:
          "radial-gradient(circle at 50% 45%, color-mix(in srgb, var(--clay) 7%, transparent), transparent 55%), radial-gradient(var(--line) 1px, transparent 1px)",
        backgroundSize: "100% 100%, 22px 22px",
      }}
    >
      {status !== "done" ? (
        status === "error" ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 text-sm text-muted">
            <p className="text-[var(--tone-rose-fg)]">{error}</p>
            <button onClick={() => { reset(false); load(true); }} className="rounded-xl bg-clay px-3 py-1.5 text-white">Tentar novamente</button>
          </div>
        ) : (
          <Loader message={message} works={wideRun || !selectedIds.length ? null : selectedIds.map((id) => allSources.find((s) => s.indexId === id)?.label ?? id)} />
        )
      ) : (
        <div className="absolute inset-0">
          <div ref={boxRef} className="absolute inset-0">
          {data && (
            <ForceGraph2D<GraphNode, GraphLink>
              ref={fgRef}
              width={size.w}
              height={size.h}
              graphData={data as never}
              backgroundColor="rgba(0,0,0,0)"
              autoPauseRedraw={false}
              d3AlphaDecay={0.018}
              d3VelocityDecay={0.32}
              cooldownTime={12000}
              warmupTicks={0}
              nodeRelSize={6}
              nodeCanvasObject={drawNode}
              nodePointerAreaPaint={paintPointer}
              nodeVisibility={visibleNode}
              linkVisibility={visibleLink}
              linkColor={(l: L) => {
                const t = l.target as N;
                const c = typeof t === "object" ? colorOf(t) : tones.root;
                const w = (l as GraphLink).weight ?? 0.5;
                if (focus) return isLinkFocused(l) ? alpha(c.fg, 0.9) : alpha(tones.muted, 0.06);
                if ((l as GraphLink).type === "relação") return alpha(c.fg, 0.34 + w * 0.46);
                return alpha(c.fg, (l as GraphLink).type === "cruzada" ? 0.16 + w * 0.22 : 0.28 + w * 0.4);
              }}
              linkWidth={(l: L) => (0.5 + ((l as GraphLink).weight ?? 0.5) * 2.4) * (isLinkFocused(l) ? 1.6 : 1)}
              linkCurvature={(l: L) => {
                const t = (l as GraphLink).type;
                if (t === "cruzada") return 0.22;
                const a = l.source as N, b = l.target as N;
                return t === "relação" && typeof a === "object" && typeof b === "object" && a.level > 0 && b.level > 0 ? 0.16 : 0;
              }}
              linkLineDash={(l: L) => ((l as GraphLink).type === "semântico" ? [4, 4] : null)}
              linkLabel={(l: L) => linkTip(l as GraphLink)}
              linkCanvasObjectMode={() => "after"}
              linkCanvasObject={drawLinkLabel}
              linkDirectionalParticles={(l: L) => (isLinkFocused(l) ? 3 : idOf(l.source as N) === data.nodes[0]?.id ? 1 : 0)}
              linkDirectionalParticleWidth={(l: L) => (isLinkFocused(l) ? 3.2 : 2)}
              linkDirectionalParticleSpeed={(l: L) => 0.0035 + ((l as GraphLink).weight ?? 0.5) * 0.004}
              linkDirectionalParticleColor={(l: L) => {
                const t = l.target as N;
                return typeof t === "object" ? colorOf(t).fg : tones.root.fg;
              }}
              onNodeHover={(n) => {
                setHover(n as N | null);
                if (boxRef.current) boxRef.current.style.cursor = n ? "pointer" : "grab";
              }}
              onNodeClick={(n) => selectNode(n as N)}
              onBackgroundClick={() => selected && selectNode(null)}
              onNodeDragEnd={(n) => {
                if ((n as GraphNode).level !== 0) {
                  n.fx = undefined;
                  n.fy = undefined;
                }
              }}
              onEngineStop={() => {
                if (!fitted.current) {
                  // eslint-disable-next-line react-hooks/immutability
                  fitted.current = true;
                  fgRef.current?.zoomToFit(800, 70);
                }
              }}
            />
          )}
          </div>

          {data && !termsOpen && (
            <button onClick={() => setTermsOpen(true)} title="Mostrar a lista de termos"
              className="absolute top-4 left-4 z-10 inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface/85 px-2.5 py-1.5 text-[12px] text-ink-soft shadow-sm backdrop-blur-md hover:bg-surface">
              <List size={14} /> Termos <span className="tabular-nums text-muted">{data.nodes.length}</span>
            </button>
          )}

          {/* filtros numa só linha: temas, tipos de termo e tipos de ligação (clicar oculta ou mostra) */}
          <div className={cx(
            "pointer-events-none absolute top-4 right-4 transition-[left] duration-300",
            termsOpen ? "left-4" : "left-[124px]",
          )}>
            <div className="pointer-events-auto flex flex-wrap items-center gap-1.5">
              {data?.clusters.map((c, i) => {
                const tone = CLUSTER_TONES[i % CLUSTER_TONES.length];
                const off = hiddenClusters.has(c.id);
                return (
                  <motion.button
                    key={c.id}
                    initial={{ opacity: 0, y: -6 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.3 + i * 0.06 }}
                    title={c.description || c.name}
                    onClick={() => setHiddenClusters((s) => {
                      const nx = new Set(s);
                      if (nx.has(c.id)) nx.delete(c.id); else nx.add(c.id);
                      return nx;
                    })}
                    className={cx(
                      "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12px] backdrop-blur-md transition-all",
                      off ? "border-line bg-surface/70 text-muted line-through opacity-60" : "bg-surface/80 text-ink-soft",
                    )}
                    style={off ? undefined : { borderColor: `var(--tone-${tone}-bd)` }}
                  >
                    <span className="size-2.5 rounded-full" style={{ background: `var(--tone-${tone}-fg)` }} />
                    {c.relation && <GitMerge size={11} className="-mr-0.5 text-muted" />}
                    {c.name}
                    <span className="text-[10.5px] tabular-nums text-muted">{clusterCounts.get(c.id) ?? 0}</span>
                  </motion.button>
                );
              })}
              {/* tipos de termo (o termo central fica sempre) e tipos de ligação, cada grupo com o seu rótulo */}
              {[
                kindCounts.length > 1 && {
                  label: "tipos", items: kindCounts, hidden: hiddenKinds, setHidden: setHiddenKinds,
                  title: (k: string, off: boolean) => `${KIND_LABEL[k] ?? k} — clique para ${off ? "mostrar" : "ocultar"} estes termos`,
                },
                relationCounts.length > 0 && {
                  label: "ligações", items: relationCounts, hidden: hiddenRelations, setHidden: setHiddenRelations,
                  title: (k: string, off: boolean) => `«A ${RELATION[k]?.verb} B» — clique para ${off ? "mostrar" : "ocultar"} estas ligações`,
                },
              ].filter((g) => !!g).map((g, gi) => (
                <motion.span key={g.label} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.7 + gi * 0.1 }}
                  className="contents">
                  <span className="ml-1 border-l border-line pl-2 text-[11px] text-muted">{g.label}</span>
                  {g.items.map((it) => {
                    const off = g.hidden.has(it.key);
                    return (
                      <button key={it.key} title={g.title(it.key, off)}
                        onClick={() => g.setHidden((s) => {
                          const nx = new Set(s);
                          if (nx.has(it.key)) nx.delete(it.key); else nx.add(it.key);
                          return nx;
                        })}
                        className={cx(
                          "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12px] backdrop-blur-md transition-all",
                          off ? "border-line bg-surface/70 text-muted line-through opacity-60" : "border-line bg-surface/80 text-ink-soft hover:bg-line/40",
                        )}>
                        {it.short}
                        <span className="text-[10.5px] tabular-nums text-muted">{it.count}</span>
                      </button>
                    );
                  })}
                </motion.span>
              ))}
            </div>
          </div>

          {/* controles */}
          <div className="absolute bottom-4 left-4 flex items-center gap-1 rounded-2xl border border-line bg-surface/85 p-1 shadow-sm backdrop-blur-md">
            {/* o ref só é lido nos cliques; a regra não o vê dentro da lista */}
            {/* eslint-disable-next-line react-hooks/refs */}
            {[
              { icon: <LocateFixed size={15} />, title: "Ajustar à tela", on: () => fgRef.current?.zoomToFit(600, 70) },
              { icon: labels ? <Tag size={15} /> : <EyeOff size={15} />, title: labels ? "Ocultar rótulos" : "Mostrar rótulos", on: () => setLabels((v) => !v) },
              {
                icon: paused ? <Play size={15} /> : <Pause size={15} />, title: paused ? "Retomar animação" : "Pausar animação",
                on: () => { if (paused) fgRef.current?.resumeAnimation(); else fgRef.current?.pauseAnimation(); setPaused((p) => !p); },
              },
            ].map((b) => (
              <button key={b.title} title={b.title} onClick={b.on}
                className="grid size-8 place-items-center rounded-xl text-muted transition-colors hover:bg-line/60 hover:text-ink">
                {b.icon}
              </button>
            ))}
            <span className="mx-1 h-5 w-px bg-line" />
            {/* como em "termos": à direita, todas as ligações; à esquerda, só as mais fortes */}
            <label className="flex items-center gap-2 px-2 text-[11.5px] text-muted"
              title="Quantas ligações mostrar: à direita, todas; à esquerda, só as mais fortes">
              <Eye size={13} /> ligações
              <input type="range" min={0} max={MAX_MIN_WEIGHT} step={0.05} value={MAX_MIN_WEIGHT - minWeight}
                onChange={(e) => setMinWeight(Math.round((MAX_MIN_WEIGHT - Number(e.target.value)) * 100) / 100)}
                className="w-24 accent-[var(--clay)]" />
            </label>
            {data && data.nodes.length > DENSITY_MIN && (
              <label className="flex items-center gap-2 px-2 text-[11.5px] text-muted"
                title="Densidade: quantos termos mostrar, dos mais relevantes aos menos relevantes">
                <CircleDot size={13} /> termos
                <input type="range" min={DENSITY_MIN} max={data.nodes.length} step={1}
                  value={maxNodes ?? data.nodes.length}
                  onChange={(e) => {
                    const v = Number(e.target.value);
                    setMaxNodes(v >= data.nodes.length ? null : v);
                  }}
                  className="w-24 accent-[var(--clay)]" />
                <span className="w-6 text-right tabular-nums">{maxNodes ?? data.nodes.length}</span>
              </label>
            )}
          </div>

          {/* metadados */}
          {data && (
            <div className="absolute right-4 bottom-4 rounded-xl bg-surface/70 px-2.5 py-1 text-[11px] text-muted backdrop-blur-md">
              {densitySet ? `${densitySet.size}/${data.nodes.length}` : data.nodes.length} termos · {data.links.length} ligações · {data.meta.paragraphs.toLocaleString("pt-BR")} parágrafos · {data.meta.scope}
              {!!data.meta.relationNodes && (
                <span title={data.meta.relationWide ? "Poucos parágrafos com os conceitos juntos nas obras selecionadas: o núcleo relacional olhou o corpus inteiro." : undefined}>
                  {` · núcleo relacional: ${data.meta.relationNodes} termos em ${data.meta.relationParagraphs} parágrafos conjuntos${data.meta.relationWide ? " (corpus inteiro)" : ""}`}
                </span>
              )}
              {(data.meta.expansions?.length ?? 0) > 0 &&
                ` · ${data.meta.expansions!.length} ${data.meta.expansions!.length === 1 ? "expansão" : "expansões"}`}
              {(data.meta.warnings?.length ?? 0) > 0 && (
                <span className="ml-1.5 cursor-help text-[var(--tone-amber-fg)]" title={data.meta.warnings!.join("\n")}>
                  · {data.meta.warnings!.length} {data.meta.warnings!.length === 1 ? "aviso" : "avisos"}
                </span>
              )}
              {saveState === "saving" && <span className="ml-1.5 text-clay">· salvando…</span>}
              {saveState === "saved" && <span className="ml-1.5 text-[var(--tone-sage-fg)]">· salvo na pesquisa e no Word</span>}
              {saveState === "stale" && (
                <span className="ml-1.5 text-[var(--tone-amber-fg)]">
                  · salvo na pesquisa; o Word está aberto — feche-o e o relatório será atualizado ao abrir ou baixar
                </span>
              )}
              {saveState === "error" && <span className="ml-1.5 text-[var(--tone-rose-fg)]">· falha ao salvar</span>}
              {saveState === "nothing" && <span className="ml-1.5">· nenhum termo novo nessa vizinhança</span>}
              {expandError && (
                <span className="ml-1.5 text-[var(--tone-rose-fg)]" title={expandError}>
                  · não foi possível expandir (tente de novo)
                </span>
              )}
            </div>
          )}

          {/* 1.4.198 (ADR 0001): o grafo lê a base canônica da pesquisa; sem «ampliar para o corpus inteiro» */}
          {data && data.meta.few && (
            <div className="absolute right-4 bottom-12 flex items-center gap-2 rounded-xl border border-[var(--tone-amber-bd)] bg-surface/90 px-2.5 py-1.5 text-[11.5px] text-ink-soft shadow-sm backdrop-blur-md">
              Poucos trechos com o termo na base canônica desta pesquisa
            </div>
          )}
        </div>
      )}
    </div>
      {/* painel do nó selecionado: coluna ao lado do grafo (não cobre nós) */}
      <AnimatePresence initial={false}>
        {selected && status === "done" && (
          <motion.aside
            key="painel"
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: PANEL_W, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            transition={{ duration: 0.3, ease: [0.2, 0.7, 0.2, 1] }}
            className="shrink-0 overflow-hidden"
          >
            <motion.div
              key={String(selected.id)}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25 }}
              className="flex h-full flex-col overflow-hidden rounded-3xl border border-line bg-surface"
              style={{ width: PANEL_W }}
            >
                <NodePanel node={selected} clusterName={data?.clusters.find((k) => k.id === selected.cluster)?.name}
                  connections={neighbors.get(String(selected.id))?.size ?? 0} relations={selRelations} colorOf={colorOf}
                  allSources={allSources} onSelect={selectNode} onExpand={expand} expanding={expanding} onResearch={onResearch} />
            </motion.div>
          </motion.aside>
        )}
      </AnimatePresence>

    </div>
  );
}
