export interface ScorePosition {
  time: number;
  measure: number;
  beat: number;
  page?: number;
  bbox?: [number, number, number, number]; // [x, y, w, h]
  confidence: number;
  latency?: number;
}

export interface AudioState {
  isListening: boolean;
  volume: number;
  stability: number;   // 0..1, audio input stability (inverse RMS std)
  confidence: number;  // score-following confidence from backend
  chroma?: number[];    // latest chroma vector (12 values), updated each frame
}

export interface MidiNote {
  pitch: number;
  start: number;
  end: number;
  velocity: number;
}

export interface TimelineEntry {
  time: number;
  chroma: number[];
  measure?: number;
}

export interface WSMessage {
  type: string;
  payload: unknown;
}