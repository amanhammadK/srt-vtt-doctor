import { z } from "zod";

export const transcribeSchema = z.object({
    audioUrl: z.string().describe("URL or path to audio file"),
    language: z.string().optional().describe("Language code (e.g., 'en', 'es')"),
    translateToEnglish: z.boolean().default(false).describe("Whether to translate to English")
});
