// Sarvam Saaras STT codes. Bulbul TTS covers a subset; the rest speak back
// in the nearest supported voice (handled in the backend).

export const LANGUAGES = [
  { code: "en-IN", label: "English", native: "English" },
  { code: "hi-IN", label: "Hindi", native: "हिन्दी" },
  { code: "bn-IN", label: "Bengali", native: "বাংলা" },
  { code: "mr-IN", label: "Marathi", native: "मराठी" },
  { code: "ta-IN", label: "Tamil", native: "தமிழ்" },
  { code: "te-IN", label: "Telugu", native: "తెలుగు" },
  { code: "gu-IN", label: "Gujarati", native: "ગુજરાતી" },
  { code: "kn-IN", label: "Kannada", native: "ಕನ್ನಡ" },
  { code: "ml-IN", label: "Malayalam", native: "മലയാളം" },
  { code: "pa-IN", label: "Punjabi", native: "ਪੰਜਾਬੀ" },
  { code: "od-IN", label: "Odia", native: "ଓଡ଼ିଆ" },
  { code: "as-IN", label: "Assamese", native: "অসমীয়া" },
  { code: "ur-IN", label: "Urdu", native: "اردو" },
  { code: "ne-IN", label: "Nepali", native: "नेपाली" },
  { code: "mai-IN", label: "Maithili", native: "मैथिली" },
  { code: "doi-IN", label: "Dogri", native: "डोगरी" },
  { code: "kok-IN", label: "Konkani", native: "कोंकणी" },
  { code: "ks-IN", label: "Kashmiri", native: "कॉशुर" },
  { code: "sd-IN", label: "Sindhi", native: "سنڌي" },
  { code: "sa-IN", label: "Sanskrit", native: "संस्कृतम्" },
  { code: "sat-IN", label: "Santali", native: "ᱥᱟᱱᱛᱟᱲᱤ" },
  { code: "mni-IN", label: "Manipuri", native: "ꯃꯤꯇꯩꯂꯣꯟ" },
  { code: "brx-IN", label: "Bodo", native: "बर'" },
];

export const DEFAULT_LANGUAGE = "en-IN";

export function labelFor(code) {
  const row = LANGUAGES.find((l) => l.code === code);
  return row?.native || row?.label || code;
}
