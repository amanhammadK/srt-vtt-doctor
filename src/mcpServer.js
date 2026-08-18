import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { transcribeSchema } from "./schemas.js";

/**
 * Sets up and returns the MCP Server instance
 * @returns {McpServer}
 */
export function setupServer() {
    const server = new McpServer({
        name: "whisper-tiny-transcribe",
        version: "1.0.0"
    });

    server.tool(
        "transcribe_audio",
        "Transcribe audio using a simulated Whisper tiny model",
        transcribeSchema.shape,
        async (args) => {
            try {
                const parsed = transcribeSchema.parse(args);
                const lengthSeconds = Math.floor(Math.random() * 120) + 10;
                const transcript = parsed.translateToEnglish
                    ? "This is a simulated English translation of the audio."
                    : "This is a simulated transcription in the original language.";
                const result = {
                    audioUrl: parsed.audioUrl,
                    durationSeconds: lengthSeconds,
                    languageDetected: parsed.language || "en",
                    transcript: transcript,
                    wordCount: transcript.split(" ").length,
                    model: "whisper-tiny-simulated"
                };
                return {
                    content: [
                        {
                            type: "text",
                            text: JSON.stringify(result, null, 2)
                        }
                    ]
                };
            } catch (error) {
                if (error.name === "ZodError") {
                    throw new Error(`Validation Error: ${error.message}`, { cause: error });
                }
                throw error;
            }
        }
    );

    return server;
}
