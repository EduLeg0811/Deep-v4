/** A grafia exibida das formas que o vocabulário do MainServer colou (o backend corrige: backend/app/thesaurus/hyphen.py).
 *  «paradireitoparadever» → «paradireito-paradever», «paradireitologoa» → «paradireitólogo(a)», «conscin-lider» →
 *  «conscin-líder». A forma segue sendo a mesma nas buscas e contagens; só o que aparece na tela muda.
 *
 *  As respostas da API (pesquisa, Thesaurus, porteira) trazem `formDisplay`; o registro guarda tudo o que já chegou. */
const SHOWN = new Map<string, string>();

export function registerFormDisplay(map: Record<string, string> | undefined | null): void {
  if (!map) return;
  for (const [k, v] of Object.entries(map)) if (k && v) SHOWN.set(k, v);
}

/** A grafia para mostrar (a própria forma, se não houver correção). */
export function formLabel(form: string): string {
  return SHOWN.get(form) ?? form;
}
