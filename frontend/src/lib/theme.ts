export type Theme = "dark" | "light";

export const THEME_KEY = "ackgate-theme";

/**
 * Runs in <head>, before anything is drawn, so a person who chose light never sees a dark flash.
 * Fixed text: nothing a person typed is ever put in it.
 */
export const THEME_SCRIPT = `try{if(localStorage.getItem("${THEME_KEY}")==="light")document.documentElement.dataset.theme="light"}catch{}`;
