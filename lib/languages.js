// Sarvam language codes. Every one of these is covered by both Saaras (speech
// to text) and Bulbul (text to speech), so all six work for a voice call — the
// backend carries 23 more that are transcribe-only.

export const LANGUAGES = [
  { code: "en-IN", label: "English", native: "English" },
  { code: "hi-IN", label: "Hindi", native: "हिन्दी" },
  { code: "bn-IN", label: "Bengali", native: "বাংলা" },
  { code: "mr-IN", label: "Marathi", native: "मराठी" },
  { code: "ta-IN", label: "Tamil", native: "தமிழ்" },
  { code: "te-IN", label: "Telugu", native: "తెలుగు" },
];

export const DEFAULT_LANGUAGE = "en-IN";

export function labelFor(code) {
  return LANGUAGES.find((l) => l.code === code)?.native || code;
}
