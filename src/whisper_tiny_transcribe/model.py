import torch
from transformers import WhisperProcessor, WhisperForConditionalGeneration

class AudioTranscriber:
    def __init__(self, model_id="openai/whisper-tiny"):
        self.processor = WhisperProcessor.from_pretrained(model_id)
        self.model = WhisperForConditionalGeneration.from_pretrained(model_id)
        
    def transcribe(self, audio_array, sampling_rate=16000):
        # audio_array should be a 1D numpy array
        input_features = self.processor(audio_array, sampling_rate=sampling_rate, return_tensors="pt").input_features
        
        # Generate token ids
        predicted_ids = self.model.generate(input_features)
        
        # Decode token ids to text
        transcription = self.processor.batch_decode(predicted_ids, skip_special_tokens=True)
        return transcription[0]
