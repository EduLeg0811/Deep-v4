import { RotateCcw, TriangleAlert } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";

/** Erro de exibição numa parte da tela (uma aba, o painel) fica contido nela: o resto do app segue funcionando.
 *  `resetKey` diferente (outra aba, outra pesquisa) tenta de novo. */
export class ErrorBoundary extends Component<
  { children: ReactNode; resetKey?: string; label?: string },
  { error: Error | null; key?: string }
> {
  state: { error: Error | null; key?: string } = { error: null, key: this.props.resetKey };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  static getDerivedStateFromProps(props: { resetKey?: string }, state: { error: Error | null; key?: string }) {
    return props.resetKey !== state.key ? { error: null, key: props.resetKey } : null;
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(`Erro ao exibir ${this.props.label ?? "esta parte"}:`, error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="rounded-2xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] p-5 text-sm text-[var(--tone-rose-fg)]">
        <div className="flex items-center gap-2 font-semibold">
          <TriangleAlert size={16} /> Não foi possível exibir {this.props.label ?? "esta parte"}.
        </div>
        <p className="mt-1 text-[13px] opacity-90">
          O restante da pesquisa continua disponível nas outras abas. Detalhe técnico: {this.state.error.message}
        </p>
        <button
          type="button"
          onClick={() => this.setState({ error: null })}
          className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-[var(--tone-rose-bd)] px-2.5 py-1 text-[12.5px] font-medium hover:bg-surface/60"
        >
          <RotateCcw size={13} /> Tentar de novo
        </button>
      </div>
    );
  }
}
