// Gerado por backend/tools/exportar_registro.py a partir de backend/app/config.py: não edite à mão.

/** Os modelos que os Ajustes oferecem (config.MODELS). */
export const MODELOS = ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.1-sol"] as const;

/** O modelo padrão do nível «rapido» (config.DEFAULTS["model"]). */
export const MODELO_RAPIDO = "gpt-6-luna";
/** O modelo padrão do nível «raciocinio» (config.DEFAULTS["reasoningModel"]). */
export const MODELO_RACIOCINIO = "gpt-6.1-terra";
/** O modelo padrão do nível «web» (config.DEFAULTS["interModel"]). */
export const MODELO_WEB = "gpt-6.1-terra";
/** O modelo da Decisions no MainServer: a Decisions API cobra a entrada aos preços dele. */
export const MODELO_DECISIONS = "gpt-6-luna";
