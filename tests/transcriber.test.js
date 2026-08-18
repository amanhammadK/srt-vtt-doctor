import { transcribeAudio } from "../src/transcriber.js";

describe("Transcriber Logic", () => {
    it("should mock a meeting transcription", () => {
        const result = transcribeAudio({
            audioUrl: "https://example.com/meeting_audio.mp3"
        });
        
        expect(result.transcript).toContain("meeting started");
        expect(result.confidence).toBeGreaterThanOrEqual(0.85);
    });

    it("should mock a podcast transcription in spanish", () => {
        const result = transcribeAudio({
            audioUrl: "https://example.com/podcast.mp3",
            language: "es"
        });
        
        expect(result.transcript).toContain("[Translated to es]");
        expect(result.transcript).toContain("podcast");
    });
});
