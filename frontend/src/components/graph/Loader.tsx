import { AnimatePresence, motion } from "motion/react";

export function Loader({ message, works }: { message: string; works: string[] | null }) {
  const dots = ["sky", "sage", "lav", "amber", "rose", "teal"];
  return (
    <div className="flex h-full flex-col items-center justify-center gap-6">
      <div className="relative size-40">
        <motion.div
          className="absolute inset-[38%] rounded-full bg-clay shadow-[0_0_40px_8px_color-mix(in_srgb,var(--clay)_35%,transparent)]"
          animate={{ scale: [1, 1.12, 1] }}
          transition={{ duration: 2, repeat: Infinity }}
        />
        {dots.map((t, i) => (
          <motion.div
            key={t}
            className="absolute inset-0"
            animate={{ rotate: 360 }}
            transition={{ duration: 6 + i * 1.3, repeat: Infinity, ease: "linear", delay: -i * 0.8 }}
          >
            <span
              className="absolute left-1/2 size-3 -translate-x-1/2 rounded-full"
              style={{ top: `${6 + (i % 3) * 9}%`, background: `var(--tone-${t}-fg)`, opacity: 0.85 }}
            />
          </motion.div>
        ))}
        <svg className="absolute inset-0 size-full text-line-strong" viewBox="0 0 100 100" fill="none">
          {[22, 34, 46].map((r) => <circle key={r} cx="50" cy="50" r={r} stroke="currentColor" strokeDasharray="2 4" strokeWidth="0.5" />)}
        </svg>
      </div>
      <div className="text-center">
        <div className="font-serif text-lg text-ink">Mapeando a constelação do termo</div>
        <AnimatePresence mode="wait">
          <motion.div key={message} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="mt-1 text-sm text-muted">
            {message}
          </motion.div>
        </AnimatePresence>
        <div className="mt-2 text-xs text-muted/80">
          Busca léxica e semântica {works?.length ? "nas obras selecionadas:" : "em todo o corpus"} · cerca de 1 minuto
        </div>
        {!!works?.length && (
          <div className="mx-auto mt-3 flex max-w-xl flex-wrap justify-center gap-1.5">
            {works.map((w, i) => (
              <motion.span
                key={w}
                initial={{ opacity: 0, y: 6, scale: 0.92 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={{ delay: 0.3 + i * 0.45, duration: 0.35 }}
                className="rounded-full border border-line bg-surface px-2.5 py-0.5 text-[11px] text-muted"
              >
                {w}
              </motion.span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
